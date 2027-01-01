#!/usr/bin/env python3
"""接続と子プロセスを持つ殻(`uar_netshell_sensors`。`sensors/`)の試験(docs/phase5a.md §11、§12)。

  drive.py BINARY links SCHEME CERTS     接続の監視: 切断を続け、再接続が予算に従い、エスカレーションすることを見る
  drive.py BINARY sample CERTS DIR       設計書 §12.2.1 のサンプルを、TLS の接続と子プロセスで動かし、ログを再生する
  drive.py BINARY burst DIR              チャネルの上限: 読みを速く大量に送る(TCP)
  drive.py BINARY port                   ポート形態: refine/ の筋書きのラウンドを枠で送り、refine/ の値と比べる
  drive.py BINARY handoff                入力の受け渡しの時間を測る
  drive.py BINARY probe CERTS [public]   接続の確認: 127.0.0.1 の TLS と、public なら公開の HTTPS の1つに1度だけ
  drive.py BINARY panic DIR              外部の Rust のパニック: 主スレッドと、入力を読むスレッド

SCHEME は tls か tcp。CERTS は certs.sh が作ったディレクトリ。サーバはどれも 127.0.0.1 で待つ。
終了コードは、すべての確認が通れば 0。
"""
import os
import select
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ACTUATOR = f"{sys.executable} -I {os.path.join(HERE, 'actuator.py')}"
REFERENCE = os.path.join(HERE, "reference.py")

OUT, EVENT, DISCARDED, PROBED = 0x81, 0x82, 0x83, 0x85
WAIT, OPEN, LINKED, COMMAND, TIMER, DONE, CANCEL = range(1, 8)
START, RETRY, UP, LOST, READING, ALERT, RESULT, TIMEOUT, CRASH = range(1, 10)
EXITED, DECIDED, SUP_EXITED, RESTARTED, SUP_RESTARTED, STOPPED, BEGAN, ENDED = range(1, 9)
KEEP, LATEST = 0, 1
LINK, PROC, CONTROLLER = 0, 1, 4


def backoff(g):
    return [0, 20, 40, 60, 80][g] if g < 5 else 100


failures = 0


def check(name, ok, detail=""):
    global failures
    print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
    if not ok:
        failures += 1


def frame(body):
    return struct.pack(">I", len(body)) + body


def message(kind, a=0, b=0, c=0):
    return struct.pack(">BQQQ", kind, a, b, c)


def inbound(worker, m, policy=KEEP, key=0):
    return struct.pack(">BBQQ", 1, policy, key, worker) + m


def reply(worker, generation, m):
    return struct.pack(">BQQ", 2, worker, generation) + m


def decode(body, arrived):
    kind = body[0]
    if kind == PROBED:
        w, g, code = struct.unpack(">QQQ", body[1:25])
        return {"kind": kind, "probed": (w, g, code), "arrived": arrived}
    stamp, logical = struct.unpack(">QQ", body[1:17])
    item = {"kind": kind, "stamp": stamp / 1e9, "time": logical, "arrived": arrived}
    rest = body[17:]
    if kind == OUT:
        item["out"] = struct.unpack(">B5Q", rest)
    elif kind == EVENT:
        item["event"] = struct.unpack(">B8Q", rest)
    elif kind == DISCARDED:
        _, w, g, k, a, b, c = struct.unpack(">BQQBQQQ", rest)
        item["reply"] = (w, g, (k, a, b, c))
    return item


class Shell:
    """殻を子プロセスとして起動し、その出力を別のスレッドで読み続ける。"""

    def __init__(self, binary, args=(), env=None):
        full = dict(os.environ)
        full.update(env or {})
        self.start = time.monotonic()
        self.child = subprocess.Popen([binary, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, bufsize=0, env=full)
        self.seen = []
        self.lock = threading.Condition()
        self.done = False
        threading.Thread(target=self._read, daemon=True).start()
        self.err = b""
        threading.Thread(target=self._read_err, daemon=True).start()

    def _read_exact(self, n):
        data = b""
        while len(data) < n:
            piece = os.read(self.child.stdout.fileno(), n - len(data))
            if not piece:
                return None
            data += piece
        return data

    def _read(self):
        while True:
            head = self._read_exact(4)
            if head is None:
                break
            body = self._read_exact(struct.unpack(">I", head)[0])
            if body is None:
                break
            item = decode(body, time.monotonic() - self.start)
            with self.lock:
                self.seen.append(item)
                self.lock.notify_all()
        with self.lock:
            self.done = True
            self.lock.notify_all()

    def _read_err(self):
        self.err = self.child.stderr.read()

    def send(self, body):
        self.child.stdin.write(frame(body))
        self.child.stdin.flush()

    def until(self, predicate, timeout, after=0):
        """`after` 番目より後に、`predicate` に合う出力が来るまで待つ。"""
        end = time.monotonic() + timeout
        with self.lock:
            while True:
                for item in self.seen[after:]:
                    if predicate(item):
                        return item
                left = end - time.monotonic()
                if left <= 0 or self.done:
                    return None
                self.lock.wait(left)

    def outs(self, kind=None, w=None):
        with self.lock:
            return [i for i in self.seen if i["kind"] == OUT and (kind is None or i["out"][0] == kind)
                    and (w is None or i["out"][1] == w)]

    def events(self, tag=None):
        with self.lock:
            return [i for i in self.seen if i["kind"] == EVENT and (tag is None or i["event"][0] == tag)]

    def wait_exit(self, timeout):
        try:
            status = self.child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.child.kill()
            status = self.child.wait()
        time.sleep(0.05)
        return status

    def close(self, timeout=10):
        try:
            self.send(bytes([3]))
        except BrokenPipeError:
            pass
        return self.wait_exit(timeout)


def is_out(kind, w=None, g=None, pred=None):
    def test(item):
        if item["kind"] != OUT or item["out"][0] != kind:
            return False
        o = item["out"]
        return (w is None or o[1] == w) and (g is None or o[2] == g) and (pred is None or pred(o))
    return test


def is_event(tag, *fields):
    def test(item):
        if item["kind"] != EVENT or item["event"][0] != tag:
            return False
        return all(f is None or item["event"][1 + i] == f for i, f in enumerate(fields))
    return test


# ── 127.0.0.1 のサーバ ──────────────────────────────────────────────────────

class Server:
    """127.0.0.1 の TCP か TLS のサーバ。`drop` なら、つながるたびにすぐ閉じる。`feed` なら、最後に
    つながった接続を持ち、`push` で読みを送る。`hold` なら、つながったまま何もしない。"""

    def __init__(self, scheme, certs, behaviour):
        self.behaviour = behaviour
        self.context = None
        if scheme == "tls":
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(os.path.join(certs, "leaf.pem"), os.path.join(certs, "leaf.key"))
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(16)
        self.port = self.listener.getsockname()[1]
        self.url = f"{scheme}://127.0.0.1:{self.port}"
        self.accepted = []
        self.handshakes_failed = 0
        self.conn = None
        self.lock = threading.Condition()
        self.running = True
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while self.running:
            try:
                sock, _ = self.listener.accept()
            except OSError:
                return
            at = time.monotonic()
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if self.context:
                try:
                    sock = self.context.wrap_socket(sock, server_side=True)
                except (ssl.SSLError, OSError):
                    self.handshakes_failed += 1
                    sock.close()
                    continue
            with self.lock:
                self.accepted.append(at)
                self.lock.notify_all()
            if self.behaviour == "drop":
                sock.close()
            else:
                with self.lock:
                    if self.conn is not None:
                        self.conn.close()
                    self.conn = sock
                    self.lock.notify_all()

    def connections(self, n, timeout):
        end = time.monotonic() + timeout
        with self.lock:
            while len(self.accepted) < n:
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self.lock.wait(left)
            return True

    def current(self, timeout=3):
        """いまの接続。殻の側が `Up` を入れた時点で、サーバの側のハンドシェイクが終わっていないことが
        ある(TLS 1.3 ではクライアントが先に終わる)ので、接続が入るまで待つ。"""
        end = time.monotonic() + timeout
        with self.lock:
            while self.conn is None:
                left = end - time.monotonic()
                if left <= 0:
                    raise RuntimeError("the server has no connection")
                self.lock.wait(left)
            return self.conn

    def push(self, key, value):
        self.current().sendall(frame(struct.pack(">QQ", key, value)))

    def push_many(self, pairs):
        self.current().sendall(b"".join(frame(struct.pack(">QQ", k, v)) for k, v in pairs))

    def drop(self):
        with self.lock:
            if self.conn is not None:
                try:
                    self.conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.conn.close()
                self.conn = None

    def close(self):
        self.running = False
        self.drop()
        self.listener.close()


def shell_env(server, certs, extra=None):
    env = {"UAR_TRACE": "1", "UAR_LINK": server.url, "UAR_CHILD": ACTUATOR}
    if certs:
        env["UAR_LINK_CA"] = os.path.join(certs, "ca.der")
    env.update(extra or {})
    return env


def summary_line(shell):
    text = shell.err.decode(errors="replace")
    lines = [line for line in text.splitlines() if line.startswith("netshell:")]
    return lines[-1] if lines else text.strip()[-300:]


# ── 接続の監視 ──────────────────────────────────────────────────────────────

def links(binary, scheme, certs):
    """接続を開くたびにサーバが閉じる。接続のアクターは失敗し、Supervisor 1 が予算(1000 の窓に3回)の
    範囲で再起動する。4回目でエスカレーションし、根が Supervisor 1 ごと再起動する。根の予算(2回)も
    使い切ると、Runtime は止まり、殻は 8 で終わる。世代 g の再接続は、backoff(g) の期限の後である。"""
    server = Server(scheme, certs, "drop")
    shell = Shell(binary, env=shell_env(server, certs if scheme == "tls" else None))
    status = shell.wait_exit(20)
    server.close()
    check("the shell ended with 8 (the runtime stopped)", status == 8, f"{status} {summary_line(shell)}")
    exits = [i["event"] for i in shell.events(EXITED) if i["event"][1] == LINK]
    gens = [e[2] for e in exits]
    check("the connection actor ended in the generations 0 to 11", gens == list(range(12)), str(gens))
    check("each ended failed (lost with a code)", all(e[3] == 1 and e[4] in (1, 3, 4) for e in exits),
          str(sorted({(e[3], e[4]) for e in exits})))
    check("the server was connected to 12 times", len(server.accepted) == 12, str(len(server.accepted)))
    decided = [i["event"][1:5] for i in shell.events(DECIDED)]
    want = ([(1, 0, 0, 1)] * 3 + [(1, 0, 0, 2), (0, 1, 1, 1)]) * 2 + [(1, 0, 0, 1)] * 3 + [(1, 0, 0, 2), (0, 1, 1, 2)]
    check("decisions: three restarts and an escalation, the root restarts the supervisor 1, twice; the third time the root escalates",
          decided == want, str(decided))
    stopped = shell.events(STOPPED)
    check("the runtime stopped: the root's restart limit", len(stopped) == 1 and stopped[0]["event"][1] == 1,
          str([i["event"] for i in stopped]))
    opens = {i["out"][2]: i for i in shell.outs(OPEN, w=LINK)}
    ends = {e["event"][2]: e for e in shell.events(EXITED) if e["event"][1] == LINK}
    check("every generation opened once", sorted(opens) == list(range(12)), str(sorted(opens)))
    # 期限の要求(`Wait`)は、アダプタの表に入り、外には出ない。開いた時刻で確かめる。
    gaps = []
    late = []
    for g in range(1, 12):
        if g not in opens or g - 1 not in ends:
            continue
        logical = opens[g]["time"] - ends[g - 1]["time"]
        # 実時間: 開いたラウンドの殻の時計は、前の世代が終わったラウンドの論理時刻に backoff を足した
        # 実時間より後である(論理時刻は実時計の切り捨てなので、終わったラウンドの時計の読みそのものより
        # 1 ミリ秒未満だけ早いことがある)。
        real = opens[g]["stamp"] * 1000 - ends[g - 1]["time"]
        gaps.append((g, backoff(g), logical, round(real, 1)))
        if logical < backoff(g) or real < backoff(g):
            late.append(g)
    check("each reconnection came after its backoff (logical time, and the shell's clock, from the round that ended the generation before)",
          not late and len(gaps) == 11, f"(generation, backoff, logical, real ms): {gaps}")
    accepted = [round((b - a) * 1000, 1) for a, b in zip(server.accepted, server.accepted[1:])]
    print(f"note the gaps between connections at the server (ms): {accepted}")
    print(f"note {summary_line(shell)}")


# ── 設計書 §12.2.1 のサンプル ───────────────────────────────────────────────

def commands(shell, key=None, value=None, g=None):
    return [i for i in shell.outs(COMMAND, w=CONTROLLER)
            if (key is None or i["out"][4] == key) and (value is None or i["out"][5] == value) and (g is None or i["out"][2] == g)]


def settle():
    """読みを次のラウンドに分ける。同じラウンドに入れば、置換の方針で最後の読みだけが届き、しきい値の
    下に戻る読み(50)が見張り役に届かない。"""
    time.sleep(0.03)


def sample(binary, certs, folder):
    path = os.path.join(folder, "uar-netshell.log")
    child_log = os.path.join(folder, "actuator.log")
    for f in (path, child_log):
        if os.path.exists(f):
            os.remove(f)
    server = Server("tls", certs, "feed")
    shell = Shell(binary, env=shell_env(server, certs, {"UAR_LOG": path, "ACTUATOR_LOG": child_log}))
    up = shell.until(is_out(LINKED, w=LINK, g=0), 5)
    child = shell.until(is_out(LINKED, w=PROC, g=0), 5)
    check("the connection (TLS, 127.0.0.1) and the child process are up (generation 0)", up is not None and child is not None)
    if up is None or child is None:
        shell.close()
        server.close()
        return

    # 1. 読みが集中する(置換の方針)。キー 0 の指示は1つだけ出る。
    server.push_many([(0, 10), (0, 50), (0, 120), (0, 130), (0, 135), (1, 20)])
    first = shell.until(is_out(COMMAND, w=CONTROLLER, pred=lambda o: o[4] == 0), 3)
    check("a burst of the key 0 gave one command", first is not None, str(first and first["out"]))
    done = shell.until(is_out(DONE, w=CONTROLLER, pred=lambda o: first and o[3] == first["out"][3]), 3)
    check("its result came first: done", done is not None and first is not None and done["out"][4] == first["out"][5] + 1,
          str(done and done["out"]))
    time.sleep(0.05)
    check("only one command for the burst", len(commands(shell, key=0)) == 1, str([i["out"] for i in commands(shell, key=0)]))

    # 2. 結果が来ない指示: 期限が先に来て、取り消しが出る。
    server.push(1, 600)
    slow = shell.until(is_out(COMMAND, w=CONTROLLER, pred=lambda o: o[5] == 600), 3)
    cancel = shell.until(is_out(CANCEL, w=CONTROLLER, pred=lambda o: slow and o[3] == slow["out"][3]), 3)
    check("a command with no result is cancelled at its deadline", slow is not None and cancel is not None,
          f"{slow and slow['out']} {cancel and cancel['out']}")
    if slow and cancel:
        waited = cancel["time"] - slow["time"]
        check("the cancel came 200 units (ms) after the reading, or later", waited >= 200, f"{waited}")

    # 3. 判断役が失敗し、再起動される。前の世代の指示の結果は、新しい世代に届かず破棄される。
    server.push(0, 50)
    settle()
    server.push(0, 350)
    pending = shell.until(is_out(COMMAND, w=CONTROLLER, pred=lambda o: o[5] == 350), 3)
    shell.send(inbound(CONTROLLER, message(CRASH)))
    restarted = shell.until(is_event(RESTARTED, CONTROLLER, 1), 3)
    check("the controller failed and was restarted (generation 1)", pending is not None and restarted is not None)
    gone = shell.until(lambda i: i["kind"] == DISCARDED, 3)
    check("the result for the old generation was discarded",
          gone is not None and pending is not None and gone["reply"] == (CONTROLLER, 0, (RESULT, pending["out"][3], 351, 0)),
          str(gone and gone["reply"]))
    time.sleep(0.3)
    stale = [i["out"] for i in shell.outs(DONE) + shell.outs(CANCEL)
             if pending and i["out"][2] == 0 and i["out"][3] == pending["out"][3]]
    check("no done and no cancel for the old generation's command", not stale, str(stale))

    # 4. 新しい世代の指示は、通し番号 0 から始まり、結果が届く。
    server.push(1, 50)
    settle()
    server.push(1, 150)
    fresh = shell.until(is_out(DONE, w=CONTROLLER, g=1), 3)
    check("the new generation's command 0 is done", fresh is not None and fresh["out"][3] == 0 and fresh["out"][4] == 151,
          str(fresh and fresh["out"]))

    # 5. 接続が切れる。接続のアクターは失敗し、世代 1 が、期限(20)の後に開き直す。
    mark = len(shell.seen)
    server.drop()
    again = shell.until(is_out(LINKED, w=LINK, g=1), 5, after=mark)
    lost = shell.until(is_event(EXITED, LINK, 0), 1, after=mark)
    reopened = shell.until(is_out(OPEN, w=LINK, g=1), 1, after=mark)
    check("the connection was lost, and the generation 1 opened again and is up", again is not None and lost is not None)
    if lost and reopened:
        check("it opened again 20 ms (its backoff) after the end, or later",
              reopened["time"] - lost["time"] >= 20 and reopened["stamp"] * 1000 - lost["time"] >= 20,
              f"logical {reopened['time'] - lost['time']}, real {reopened['stamp'] * 1000 - lost['time']:.1f} ms")
    server.connections(2, 3)
    server.push(0, 50)
    settle()
    server.push(0, 160)
    later = shell.until(is_out(DONE, w=CONTROLLER, pred=lambda o: o[4] == 161), 3)
    check("readings over the new connection reach the watchers: done", later is not None)

    # 6. 子プロセスが終わる。子プロセスのアクターは失敗し、世代 1 で起動し直す。
    mark = len(shell.seen)
    server.push(0, 50)
    settle()
    server.push(0, 999)
    ended = shell.until(is_event(EXITED, PROC, 0), 3, after=mark)
    check("the child process exited; its actor failed with 16 + 3",
          ended is not None and ended["event"][3] == 1 and ended["event"][4] == 19, str(ended and ended["event"]))
    back = shell.until(is_out(LINKED, w=PROC, g=1), 3, after=mark)
    reopened = shell.until(is_out(OPEN, w=PROC, g=1), 1, after=mark)
    check("a new child process runs for the generation 1", back is not None)
    if ended and reopened:
        check("it was started 20 ms (its backoff) after the end, or later", reopened["time"] - ended["time"] >= 20,
              f"logical {reopened['time'] - ended['time']}")
    cancelled = shell.until(is_out(CANCEL, w=CONTROLLER, pred=lambda o: any(c["out"][3] == o[3] and c["out"][2] == o[2] for c in commands(shell, value=999))), 3)
    check("the command that the old child took is cancelled at its deadline", cancelled is not None)
    server.push(1, 50)
    settle()
    server.push(1, 170)
    last = shell.until(is_out(DONE, w=CONTROLLER, pred=lambda o: o[4] == 171), 3)
    check("the new child process answers", last is not None)

    time.sleep(0.1)
    status = shell.close()
    server.close()
    check("the shell ended with 0 when its input closed", status == 0, f"{status} {summary_line(shell)}")
    print(f"note {summary_line(shell)}")
    lines = open(child_log).read().splitlines()
    pids = sorted({line.split()[0] for line in lines})
    check("two child processes ran", len(pids) == 2, str(pids))
    check("the first child process got the cancel of the command 1", any("cancel 4 0 1" in line for line in lines))
    live = [p for p in pids if alive(int(p))]
    check("no child process is left", not live, str(live))

    # 7. 入力ログの再生: どのラウンドも同じ出力。指示の列も、元の実行で標準出力に出たものと同じ。
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
    line = result.stderr.strip().splitlines()[-2] if len(result.stderr.strip().splitlines()) > 1 else result.stderr.strip()
    check("the replay of the log: every round the same", result.returncode == 0 and "mismatched=0" in result.stderr, line)
    print(f"note the log has {os.path.getsize(path)} bytes")
    logged = logged_commands(path)
    live_commands = [i["out"] for i in shell.outs(COMMAND, w=CONTROLLER)]
    check("the commands in the log are those of the run", logged == live_commands, f"{len(logged)} commands")

    # 8. 同じログをポート形態で別のプロセスから送る: 出力は、ログに書かれたものとバイトで同じ。
    port_replay(binary, path)

    # 9. 参照実装(Kernel もアダプタも使わない Python)の判断と突き合わせる。
    result = subprocess.run([sys.executable, "-I", REFERENCE, path], capture_output=True, text=True, timeout=60)
    print(result.stdout.strip())
    check("the reference implementation decides the same", result.returncode == 0, result.stdout.strip().splitlines()[-1])


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    status = open(f"/proc/{pid}/stat").read().split()[2] if os.path.exists(f"/proc/{pid}/stat") else "?"
    return status != "Z"


def log_frames(path):
    data = open(path, "rb").read()
    i = 0
    while i < len(data):
        (n,) = struct.unpack(">I", data[i:i + 4])
        yield data[i + 4:i + 4 + n]
        i += 4 + n


def log_rounds(path):
    """ログを、ラウンドごとの (入力の本体の列, 出力の本体の列) にする。"""
    it = log_frames(path)
    for head in it:
        dt, nr, ni = struct.unpack(">QQQ", head[1:25])
        inputs = [head] + [next(it) for _ in range(nr + ni)]
        outs = next(it)
        ns, nd, ne = struct.unpack(">QQQ", outs[1:25])
        outputs = [outs] + [next(it) for _ in range(ns + nd + ne + 1)]
        yield inputs, outputs


def logged_commands(path):
    found = []
    for _, outputs in log_rounds(path):
        for b in outputs:
            if b[0] == 0x91 and b[1] == COMMAND:
                o = struct.unpack(">B5Q", b[1:42])
                if o[1] == CONTROLLER:
                    found.append(o)
    return found


class Port:
    """ポート形態の殻。要求はラウンドの入力の枠の列、応答はその出力の枠の列(終わりは 0x45)。"""

    def __init__(self, binary):
        self.child = subprocess.Popen([binary, "port"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, bufsize=0)

    def read_exact(self, n):
        data = b""
        while len(data) < n:
            piece = os.read(self.child.stdout.fileno(), n - len(data))
            if not piece:
                raise EOFError("the port form closed its output")
            data += piece
        return data

    def round(self, bodies):
        self.child.stdin.write(b"".join(frame(b) for b in bodies))
        self.child.stdin.flush()
        out = []
        while True:
            body = self.read_exact(struct.unpack(">I", self.read_exact(4))[0])
            out.append(body)
            if body[0] == 0x45:
                return out

    def close(self):
        self.child.stdin.close()
        status = self.child.wait(timeout=10)
        return status, self.child.stderr.read().decode()


def port_replay(binary, path):
    port = Port(binary)
    same, rounds = 0, 0
    for inputs, outputs in log_rounds(path):
        rounds += 1
        if port.round(inputs) == outputs:
            same += 1
    status, err = port.close()
    check("the log sent in port form from another process: every round's outputs are those in the log",
          same == rounds and rounds > 0 and status == 0, f"{same} of {rounds} rounds, status {status} {err.strip()}")


# ── ポート形態で refine/ の筋書きを送る ──────────────────────────────────────

def round_bodies(dt, replies, inputs):
    return [struct.pack(">BQQQ", 0x52, dt, len(replies), len(inputs))] + replies + inputs


def kept(w, m):
    return inbound(w, m)


def reading(k, v, t):
    return inbound(k + 2, message(READING, k, v, t), policy=LATEST, key=k)


SROUNDS = [
    (0, [], []),
    (0, [], [kept(0, message(START, 0, 0)), kept(1, message(START, 0, 0))]),
    (5, [reply(0, 0, message(UP)), reply(1, 0, message(UP))], [reading(0, 40, 5), reading(0, 120, 5), reading(0, 130, 5), reading(1, 20, 5)]),
    (10, [reply(4, 0, message(RESULT, 0, 7))], [reading(1, 150, 15)]),
    (200, [reply(4, 0, message(RESULT, 1, 8))], []),
    (5, [], [reading(0, 50, 220)]),
    (5, [], [reading(0, 170, 225)]),
    (5, [], [kept(4, message(CRASH))]),
    (5, [reply(4, 0, message(RESULT, 2, 9))], []),
    (200, [], [reading(1, 40, 435)]),
    (5, [], [reading(1, 190, 440)]),
    (5, [reply(4, 1, message(RESULT, 0, 11))], []),
    (5, [reply(0, 0, message(LOST, 1))], []),
    (0, [], [kept(0, message(START, 1, 450))]),
    (20, [], []),
    (5, [reply(0, 1, message(LOST, 2))], []),
    (5, [reply(0, 2, message(LOST, 2))], []),
    (5, [reply(0, 3, message(LOST, 2))], []),
    (5, [reply(0, 4, message(LOST, 2))], []),
    (5, [reply(1, 0, message(LOST, 3))], []),
]

# refine/src/Sensors.antt の sensors-sent、sensors-discarded、sensors-ends(`refl` で計算したもの)
WANT_SENT = [(OPEN, 0, 0, 0, 0, 0), (OPEN, 1, 0, 0, 0, 0), (LINKED, 0, 0, 0, 0, 0), (LINKED, 1, 0, 0, 0, 0),
             (COMMAND, 4, 0, 0, 0, 130), (DONE, 4, 0, 0, 7, 0), (COMMAND, 4, 0, 1, 1, 150), (CANCEL, 4, 0, 1, 0, 0),
             (COMMAND, 4, 0, 2, 0, 170), (COMMAND, 4, 1, 0, 1, 190), (DONE, 4, 1, 0, 11, 0), (OPEN, 0, 1, 0, 0, 0)]
WANT_DISCARDED = [(4, 0, (RESULT, 2, 9, 0))]
WANT_ENDS = [(EXITED, 4, 0, 1, 1), (DECIDED, 0, 0, 4, 1), (RESTARTED, 4, 1),
             (EXITED, 0, 0, 1, 1), (DECIDED, 1, 0, 0, 1), (RESTARTED, 0, 1),
             (EXITED, 0, 1, 1, 2), (DECIDED, 1, 0, 0, 1), (RESTARTED, 0, 2),
             (EXITED, 0, 2, 1, 2), (DECIDED, 1, 0, 0, 1), (RESTARTED, 0, 3),
             (EXITED, 0, 3, 1, 2), (DECIDED, 1, 0, 0, 2), (SUP_EXITED, 1), (DECIDED, 0, 1, 1, 1), (RESTARTED, 0, 4),
             (SUP_RESTARTED, 1), (EXITED, 0, 4, 1, 2), (DECIDED, 1, 0, 0, 1), (RESTARTED, 0, 5),
             (EXITED, 1, 0, 1, 3), (DECIDED, 2, 0, 1, 1), (RESTARTED, 1, 1)]
FIELDS = {EXITED: 4, DECIDED: 4, SUP_EXITED: 1, RESTARTED: 2, SUP_RESTARTED: 1, STOPPED: 1}


def port(binary):
    """別のプロセス(この Python)が、ポート形態で refine/ の筋書きのラウンドを送る。"""
    p = Port(binary)
    sent, discarded, ends, events = [], [], [], []
    for dt, replies, inputs in SROUNDS:
        for b in p.round(round_bodies(dt, replies, inputs)):
            if b[0] == 0x91:
                sent.append(struct.unpack(">B5Q", b[1:42]))
            elif b[0] == 0x93:
                _, w, g, k, a, bb, c = struct.unpack(">BQQBQQQ", b[1:43])
                discarded.append((w, g, (k, a, bb, c)))
            elif b[0] == 0x92:
                e = struct.unpack(">B8Q", b[1:66])
                events.append(b[1:66])
                if e[0] in FIELDS:
                    ends.append(e[:1 + FIELDS[e[0]]])
    status, err = p.close()
    check("port form: the outputs are refine's sensors-sent", sent == WANT_SENT, str(sent))
    check("port form: the discarded results are refine's sensors-discarded", discarded == WANT_DISCARDED, str(discarded))
    check("port form: the supervision events are refine's sensors-ends", ends == WANT_ENDS, str(ends))
    check("port form: ended with 0 when its input closed", status == 0, f"{status} {err.strip()}")
    # 同じ実行ファイルの中で筋書きを行った結果(`run_sensors`、契約は sensors_run)と同じ観測イベント
    result = subprocess.run([binary, "script"], capture_output=True, timeout=60)
    linked, data, i = [], result.stdout, 0
    while i < len(data):
        (n,) = struct.unpack(">I", data[i:i + 4])
        body = data[i + 4:i + 4 + n]
        i += 4 + n
        if body[0] == EVENT:
            linked.append(body[17:])
    check("the events taken round by round in port form, put together, are those of the run in one process",
          events == linked and len(events) > 0, f"{len(events)} and {len(linked)} events")


# ── チャネルの上限 ──────────────────────────────────────────────────────────

def burst(binary, folder):
    """チャネルの上限を 8 にし、読みを 20,000 個、速く送る。どれもしきい値より下で、最後だけがしきい値を
    越える。殻は何も捨てず、最後の読みが見張り役に届いて指示が出る。"""
    server = Server("tcp", None, "feed")
    shell = Shell(binary, env=shell_env(server, None, {"UAR_CHANNEL": "8", "UAR_TRACE": "0"}))
    up = shell.until(is_out(LINKED, w=LINK, g=0), 5)
    check("connected (TCP)", up is not None)
    pairs = [(n % 2, n % 97) for n in range(20000)] + [(0, 250), (1, 260)]
    start = time.monotonic()
    server.push_many(pairs)
    took = time.monotonic() - start
    a = shell.until(is_out(COMMAND, w=CONTROLLER, pred=lambda o: o[4] == 0), 10)
    b = shell.until(is_out(COMMAND, w=CONTROLLER, pred=lambda o: o[4] == 1), 10)
    status = shell.close()
    server.close()
    got = [i["out"][4:] for i in shell.outs(COMMAND, w=CONTROLLER)]
    check("the last reading of each key reached its watcher: two commands, 250 and 260",
          a is not None and b is not None and sorted(got) == [(0, 250), (1, 260)], str(got))
    line = summary_line(shell)
    check("nothing was dropped", "dropped=0" in line, line)
    check("ended with 0", status == 0, str(status))
    print(f"note the server's sendall of {len(pairs)} frames took {took * 1000:.1f} ms; {line}")


def handoff(binary):
    """入力を読むスレッドから主スレッドの `wait` までの受け渡しの時間を測る。標準入力に、殻が読み捨てる
    枠(本体 [0x09])を、2 ms おきに 2,000 個と、間を置かずに 2,000 個送る。殻は終わりに分布を報告する。"""
    server = Server("tcp", None, "feed")
    for spaced in (True, False):
        shell = Shell(binary, env=shell_env(server, None, {"UAR_TRACE": "0", "UAR_HANDOFF": "1"}))
        up = shell.until(is_out(LINKED, w=LINK, g=0), 5)
        check("connected (TCP)", up is not None)
        for _ in range(2000):
            shell.send(bytes([0x09]))
            if spaced:
                time.sleep(0.002)
        status = shell.close()
        text = shell.err.decode(errors="replace")
        lines = [line for line in text.splitlines() if line.startswith("hand-off")]
        check("ended with 0", status == 0, str(status))
        print(f"note {'2 ms apart' if spaced else 'back to back'}: " + (lines[-1] if lines else text[-300:]))
    server.close()


# ── 接続の確認 ──────────────────────────────────────────────────────────────

def probe_once(binary, env):
    full = dict(os.environ)
    full.update(env)
    result = subprocess.run([binary, "probe"], capture_output=True, timeout=30, env=full)
    items, data, i = [], result.stdout, 0
    while i < len(data):
        (n,) = struct.unpack(">I", data[i:i + 4])
        items.append(decode(data[i + 4:i + 4 + n], 0))
        i += 4 + n
    return result.returncode, items, result.stderr.decode(errors="replace").strip()


def probe(binary, certs, public):
    server = Server("tls", certs, "hold")
    status, items, err = probe_once(binary, {"UAR_LINK": server.url, "UAR_LINK_CA": os.path.join(certs, "ca.der")})
    check("127.0.0.1, trusting the test's CA: the handshake completes", status == 0 and items and items[0]["probed"][2] == 0,
          f"{status} {err.splitlines()[-1] if err else ''}")
    status, items, err = probe_once(binary, {"UAR_LINK": server.url, "UAR_LINK_CA": os.path.join(certs, "other.der")})
    check("127.0.0.1, trusting another CA: the handshake fails (code 3)", status == 23, f"{status} {err.splitlines()[0] if err else ''}")
    status, items, err = probe_once(binary, {"UAR_LINK": server.url, "UAR_LINK_CA": "webpki"})
    check("127.0.0.1, trusting the public CAs of webpki-roots: the handshake fails (code 3)", status == 23,
          f"{status} {err.splitlines()[0] if err else ''}")
    server.close()
    if public:
        status, items, err = probe_once(binary, {"UAR_LINK": f"tls://{public}", "UAR_LINK_CA": "webpki"})
        check(f"{public}, trusting the public CAs of webpki-roots: one handshake completes", status == 0,
              f"{status} {err.splitlines()[-1] if err else ''}")


# ── パニック ────────────────────────────────────────────────────────────────

def panic(binary, folder):
    for where in ("main", "thread"):
        path = os.path.join(folder, f"uar-panic-{where}.log")
        child_log = os.path.join(folder, f"actuator-panic-{where}.log")
        for f in (path, child_log):
            if os.path.exists(f):
                os.remove(f)
        server = Server("tcp", None, "feed")
        shell = Shell(binary, env=shell_env(server, None, {"UAR_PANIC": where, "UAR_LOG": path, "ACTUATOR_LOG": child_log}))
        ready = shell.until(is_out(LINKED, w=PROC, g=0), 5) and shell.until(is_out(LINKED, w=LINK, g=0), 5)
        server.push(0, 150)
        shell.until(is_out(DONE, w=CONTROLLER), 3)
        time.sleep(0.05)
        shell.send(bytes([0x7E]))
        try:
            status = shell.child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            status = None
        time.sleep(0.3)
        err = shell.err.decode(errors="replace").strip()
        pids = sorted({line.split()[0] for line in open(child_log).read().splitlines()}) if os.path.exists(child_log) else []
        left = [p for p in pids if alive(int(p))]
        replay = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
        print(f"note panic in {where}: ready={bool(ready)} exit={status} "
              f"(signal {-status if status is not None and status < 0 else '-'}) child left={left} "
              f"log={os.path.getsize(path)} bytes, replay: {replay.stderr.strip().splitlines()[-2:] if replay.stderr else ''}")
        print("note stderr: " + " | ".join(err.splitlines()[:3]))
        if status is None:
            shell.child.kill()
            shell.child.wait()
            print(f"note panic in {where}: the shell did not end within 3 s; killed")
        check(f"panic in {where}: the process ended by SIGABRT", status == -6, str(status))
        check(f"panic in {where}: the child process did not outlive it", not left, str(left))
        check(f"panic in {where}: the rounds logged before it replay the same", "mismatched=0" in replay.stderr,
              replay.stderr.strip()[-120:])
        server.close()


def main():
    binary, what = sys.argv[1], sys.argv[2]
    if what == "links":
        links(binary, sys.argv[3], sys.argv[4])
    elif what == "sample":
        sample(binary, sys.argv[3], sys.argv[4])
    elif what == "burst":
        burst(binary, sys.argv[3])
    elif what == "port":
        port(binary)
    elif what == "handoff":
        handoff(binary)
    elif what == "probe":
        probe(binary, sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    elif what == "panic":
        panic(binary, sys.argv[3])
    else:
        print(__doc__)
        sys.exit(2)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
