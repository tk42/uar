#!/usr/bin/env python3
"""WebSocket と HTTP の殻(`uar_netshell`、サンプル `uar_feed`)の試験(docs/phase5a.md §16)。

  feed.py BINARY ws SCHEME CERTS DIR   WebSocket: 購読、再接続と購読し直し、生存確認、上限を越える
                                       メッセージ、閉じる枠、後退の戻しと揺らぎ(SCHEME は ws か wss)
  feed.py BINARY http CERTS DIR        HTTP: 普通の答え、期限を過ぎる答え、誤りの状態、接続の拒否、HTTPS
  feed.py BINARY recover DIR           落ちた後の復旧: 決めた時点で SIGKILL し、起こし直す
  feed.py BINARY latency DIR           WebSocket のメッセージから指示の出力までの時間と、何もしない時の
                                       ログの伸び
  feed.py BINARY signals DIR           止める合図(docs/phase5a.md §17): 接続が開いている時、HTTP の要求が
                                       済んでいない時、ラウンドの途中に各シグナルを送り、終了コード、閉じる
                                       枠、終わる前の fdatasync(strace があれば)、起こし直した後の復旧を
                                       確かめる。パニックの前の fdatasync も

サーバはどれも 127.0.0.1 で待つ(このスクリプトの中のスレッド)。各実行の後に、入力ログを再生し
(mismatched=0)、ポート形態の別のプロセスに同じラウンドを行わせて、出力がログとバイト単位で
同じかを見る。終了コードは、すべての確認が通れば 0。
"""
import base64
import hashlib
import http.server
import json
import os
import shutil
import signal as signals
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time

OUT, EVENT, DISCARDED, PROBED, RECOVERED = 0x81, 0x82, 0x83, 0x85, 0x86
(WAIT, OPEN, LINKED, SEND, PING, BEAT, COMMAND, ONCE, TIMER, DONE, REFUSED, FAILED, CANCEL,
 UNKNOWN) = range(1, 15)
(M_START, M_PLAN, M_GO, M_RETRY, M_UP, M_LOST, M_CHECK, M_PONG, M_STEADY, M_SEED, M_WANT, M_SUBS,
 M_READING, M_ALERT, M_ONCE, M_RESPONSE, M_UNKNOWN, M_TIMEOUT, M_CRASH) = range(1, 20)
EXITED, DECIDED, SUP_EXITED, RESTARTED, SUP_RESTARTED, STOPPED, BEGAN, ENDED = range(1, 9)
KEEP, LATEST = 0, 1
LINK, PACER, CONTROLLER = 0, 1, 4
SUB, UNSUB = 1, 2

failures = 0


def check(name, ok, detail=""):
    global failures
    print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
    if not ok:
        failures += 1


# ── 枠 ──────────────────────────────────────────────────────────────────────

def frame(body):
    return struct.pack(">I", len(body)) + body


def msg(kind, a=0, b=0, c=0, d=0):
    return struct.pack(">B4Q", kind, a, b, c, d)


def inbound(worker, m, policy=KEEP, key=0):
    return struct.pack(">BBQQ", 1, policy, key, worker) + m


def decode(body, arrived):
    kind = body[0]
    if kind == PROBED:
        return {"kind": kind, "probed": struct.unpack(">QQQ", body[1:25]), "arrived": arrived}
    stamp, logical = struct.unpack(">QQ", body[1:17])
    item = {"kind": kind, "stamp": stamp / 1e9, "time": logical, "arrived": arrived}
    rest = body[17:]
    if kind == OUT:
        item["out"] = struct.unpack(">B5Q", rest)
    elif kind == EVENT:
        item["event"] = struct.unpack(">B8Q", rest)
    elif kind == DISCARDED:
        _, w, g, k, a, b, c, d = struct.unpack(">BQQB4Q", rest)
        item["reply"] = (w, g, (k, a, b, c, d))
    elif kind == RECOVERED:
        rounds, outstanding, retried, told, unmarked, cut = struct.unpack(">6Q", rest)
        item.update(rounds=rounds, outstanding=outstanding, retried=retried, told=told, unmarked=unmarked, cut=cut)
    return item


def is_out(k, w=None, g=None, a=None, b=None):
    def test(item):
        if item["kind"] != OUT:
            return False
        o = item["out"]
        return o[0] == k and (w is None or o[1] == w) and (g is None or o[2] == g) and \
            (a is None or o[3] == a) and (b is None or o[4] == b)
    return test


def is_event(tag, a=None, b=None, c=None, d=None):
    def test(item):
        if item["kind"] != EVENT:
            return False
        e = item["event"]
        return e[0] == tag and all(x is None or e[i + 1] == x for i, x in enumerate((a, b, c, d)))
    return test


class Shell:
    """殻を子プロセスとして起動し、その出力を別のスレッドで読み続ける。"""

    def __init__(self, binary, args=(), env=None):
        full = dict(os.environ)
        for name in [n for n in full if n.startswith("UAR_")]:
            del full[name]
        full.update(env or {})
        self.start = time.monotonic()
        self.errfile = tempfile.TemporaryFile()
        self.child = subprocess.Popen([binary, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=self.errfile, bufsize=0, env=full)
        self.seen = []
        self.cv = threading.Condition()
        self.done = False
        threading.Thread(target=self._read, daemon=True).start()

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
            item = decode(body, time.monotonic())
            with self.cv:
                self.seen.append(item)
                self.cv.notify_all()
        with self.cv:
            self.done = True
            self.cv.notify_all()

    def send(self, body):
        try:
            self.child.stdin.write(frame(body))
            self.child.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass

    def until(self, predicate, timeout, after=0):
        end = time.monotonic() + timeout
        with self.cv:
            while True:
                for item in self.seen[after:]:
                    if predicate(item):
                        return item
                left = end - time.monotonic()
                if left <= 0 or self.done:
                    return None
                self.cv.wait(left)

    def all(self, predicate):
        with self.cv:
            return [i for i in self.seen if predicate(i)]

    def mark(self):
        with self.cv:
            return len(self.seen)

    def now(self):
        """殻の論理時刻の見積もり: 最後に見た出力の論理時刻と、その後の実時間(1 単位 1 ms)。"""
        with self.cv:
            timed = [i for i in self.seen if "time" in i]
        if not timed:
            return int((time.monotonic() - self.start) * 1000)
        last = timed[-1]
        return last["time"] + int((time.monotonic() - last["arrived"]) * 1000)

    def err(self):
        self.errfile.seek(0)
        return self.errfile.read().decode(errors="replace")

    def close(self, timeout=10):
        self.send(bytes([3]))
        try:
            self.child.stdin.close()
        except Exception:
            pass
        try:
            status = self.child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.child.kill()
            status = self.child.wait()
        with self.cv:
            while not self.done:
                self.cv.wait(1)
        return status, self.err()

    def kill(self):
        if self.child.poll() is None:
            self.child.kill()
        return self.child.wait()


# ── 入力ログ ────────────────────────────────────────────────────────────────

def log_bodies(path):
    data = open(path, "rb").read()
    bodies, at = [], 0
    while at + 4 <= len(data):
        (size,) = struct.unpack(">I", data[at:at + 4])
        if at + 4 + size > len(data):
            break
        bodies.append(data[at + 4:at + 4 + size])
        at += 4 + size
    return bodies


def log_rounds(path):
    """ログのラウンドの (入力の本体の列, 出力の本体の列と終わり)。出力が全部書かれていなければ、
    出力は None。"""
    bodies = log_bodies(path)
    rounds, i = [], 0
    while i < len(bodies) and bodies[i][:1] == b"\x52":
        nr, ni = struct.unpack(">QQ", bodies[i][9:25])
        if i + 1 + nr + ni > len(bodies):
            break
        inputs = bodies[i:i + 1 + nr + ni]
        i += 1 + nr + ni
        outs = None
        if i < len(bodies) and bodies[i][:1] == b"\x4f":
            ns, nd, ne = struct.unpack(">QQQ", bodies[i][1:25])
            if i + 1 + ns + nd + ne < len(bodies) and bodies[i + 1 + ns + nd + ne] == b"\x45":
                outs = bodies[i:i + 2 + ns + nd + ne]
                i += 2 + ns + nd + ne
        rounds.append((inputs, outs))
        if outs is None:
            break
    return rounds


def log_starts(path):
    """ログの外からの入力のうち、接続のアクターへの Start(g, t) の、世代ごとの t。"""
    starts = {}
    for inputs, _ in log_rounds(path):
        for b in inputs[1:]:
            if b[0] == 1 and struct.unpack(">Q", b[10:18])[0] == LINK and b[18] == M_START:
                g, t = struct.unpack(">QQ", b[19:35])
                starts.setdefault(g, t)
    return starts


def replay_and_port(binary, path, label):
    """入力ログを再生し、ポート形態の別のプロセスでも同じラウンドを行う。"""
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=300)
    line = [x for x in result.stderr.splitlines() if x.startswith("replay:")]
    line = line[-1] if line else result.stderr.strip()[-200:]
    check(f"{label} the log replays the same", result.returncode == 0 and "mismatched=0" in line, line)
    rounds = [r for r in log_rounds(path) if r[1] is not None]
    feed = b"".join(frame(b) for r in rounds for b in r[0])
    want = b"".join(frame(b) for r in rounds for b in r[1])
    port = subprocess.run([binary, "port"], input=feed, capture_output=True, timeout=300)
    check(f"{label} the port form in another process gives the log's outputs, byte for byte",
          port.returncode == 0 and port.stdout == want,
          f"{len(rounds)} rounds, {len(want)} bytes wanted, {len(port.stdout)} got, status {port.returncode}")


# ── WebSocket のサーバ ──────────────────────────────────────────────────────

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def ws_frame(op, payload):
    n = len(payload)
    if n < 126:
        head = bytes([0x80 | op, n])
    elif n < 65536:
        head = bytes([0x80 | op, 126]) + struct.pack(">H", n)
    else:
        head = bytes([0x80 | op, 127]) + struct.pack(">Q", n)
    return head + payload


def ws_parse(buf):
    if len(buf) < 2:
        return None
    op, masked, n, at = buf[0] & 0x0F, buf[1] & 0x80, buf[1] & 0x7F, 2
    if n == 126:
        if len(buf) < 4:
            return None
        n, at = struct.unpack(">H", buf[2:4])[0], 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n, at = struct.unpack(">Q", buf[2:10])[0], 10
    mask = b"\0\0\0\0"
    if masked:
        if len(buf) < at + 4:
            return None
        mask, at = buf[at:at + 4], at + 4
    if len(buf) < at + n:
        return None
    payload = bytes(x ^ mask[i % 4] for i, x in enumerate(buf[at:at + n]))
    return op, payload, at + n


class WsServer:
    """キーごとの読みを押し出す WebSocket のサーバ。接続ごとの振る舞いは `plan` の順に使い、尽きたら
    `default` を使う。振る舞い: drop(秒後に TCP を切る)、close((秒, コード)の閉じる枠)、mute(ping に
    答えない)、oversize((秒, バイト数)のテキスト)、big((秒, バイト数)の上限内のテキスト)、reject
    (開く要求に 503 で答える)。"""

    def __init__(self, certs=None):
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.context = None
        if certs:
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(os.path.join(certs, "leaf.pem"), os.path.join(certs, "leaf.key"))
        self.url = f"{'wss' if certs else 'ws'}://127.0.0.1:{self.port}/feed"
        self.plan = []
        self.default = {}
        self.conns = []
        self.values = {0: 10, 1: 20}
        self.sent_at = {}
        self.lock = threading.Lock()
        self.stopped = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.stopped:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            with self.lock:
                behavior = self.plan.pop(0) if self.plan else dict(self.default)
                c = {"opened": time.monotonic(), "up": None, "subs": [], "unsubs": [], "pings": 0, "ended": None,
                     "behavior": behavior, "out": [], "wake": socket.socketpair(), "drop": False}
                self.conns.append(c)
            threading.Thread(target=self._serve, args=(raw, c), daemon=True).start()

    def stop(self):
        self.stopped = True
        try:
            self.listener.close()
        except OSError:
            pass
        with self.lock:
            for c in self.conns:
                c["drop"] = True
                self._wake(c)

    def _wake(self, c):
        try:
            c["wake"][0].send(b"x")
        except OSError:
            pass

    def set_value(self, k, v):
        with self.lock:
            self.values[k] = v
            for c in self.conns:
                if c["ended"] is None and c["up"] is not None and k in c["subs"] and k not in c["unsubs"][-1:]:
                    c["out"].append((k, v))
                    self._wake(c)

    def drop_all(self):
        with self.lock:
            for c in self.conns:
                if c["ended"] is None:
                    c["drop"] = True
                    self._wake(c)

    def live(self):
        with self.lock:
            return [c for c in self.conns if c["ended"] is None and c["up"] is not None]

    def _serve(self, raw, c):
        b = c["behavior"]
        s = raw
        try:
            raw.settimeout(5)
            if self.context:
                s = self.context.wrap_socket(raw, server_side=True)
            head = b""
            while b"\r\n\r\n" not in head:
                piece = s.recv(4096)
                if not piece:
                    raise OSError("closed before the upgrade")
                head += piece
            if b.get("reject"):
                s.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return
            key = ""
            for line in head.decode(errors="replace").split("\r\n"):
                if line.lower().startswith("sec-websocket-key:"):
                    key = line.split(":", 1)[1].strip()
            accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            s.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
            c["up"] = time.monotonic()
            self._loop(s, c, head.split(b"\r\n\r\n", 1)[1])
        except (OSError, ssl.SSLError, ValueError):
            pass
        finally:
            c["ended"] = time.monotonic()
            try:
                s.close()
            except OSError:
                pass

    def _send_reading(self, s, k, v, pad=0):
        text = json.dumps({"key": k, "value": v})
        if pad:
            text = text[:-1] + ', "pad": "' + "x" * max(0, pad - len(text) - 11) + '"}'
        now = time.monotonic()
        s.sendall(ws_frame(1, text.encode()))
        self.sent_at.setdefault((k, v), now)

    def _loop(self, s, c, buf):
        import select
        b = c["behavior"]
        wake = c["wake"][1]
        closing = None
        oversize_done = big_done = False
        while True:
            now = time.monotonic() - c["up"]
            if c["drop"] or ("drop" in b and now >= b["drop"]):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                return
            if "close" in b and closing is None and now >= b["close"][0]:
                s.sendall(ws_frame(8, struct.pack(">H", b["close"][1]) + b"bye"))
                closing = time.monotonic()
            if closing is not None and time.monotonic() - closing > 1.0:
                return
            if "oversize" in b and not oversize_done and now >= b["oversize"][0]:
                s.sendall(ws_frame(1, b"y" * b["oversize"][1]))
                oversize_done = True
            if "big" in b and not big_done and now >= b["big"][0] and 0 in c["subs"]:
                self._send_reading(s, 0, 177, pad=b["big"][1])
                big_done = True
            with self.lock:
                outs, c["out"] = c["out"], []
            for k, v in outs:
                self._send_reading(s, k, v)
            while True:
                got = ws_parse(buf)
                if got is None:
                    break
                op, payload, used = got
                buf = buf[used:]
                if op == 1:
                    try:
                        m = json.loads(payload.decode())
                    except ValueError:
                        continue
                    k = m.get("key")
                    if m.get("op") == "subscribe":
                        with self.lock:
                            c["subs"].append(k)
                            v = self.values.get(k, 0)
                        self._send_reading(s, k, v)
                    elif m.get("op") == "unsubscribe":
                        with self.lock:
                            c["unsubs"].append(k)
                elif op == 9:
                    c["pings"] += 1
                    if not b.get("mute"):
                        s.sendall(ws_frame(10, payload))
                elif op == 8:
                    c["client_close"] = struct.unpack(">H", payload[:2])[0] if len(payload) >= 2 else None
                    if closing is None:
                        s.sendall(ws_frame(8, payload[:2]))
                    return
            pending = s.pending() if isinstance(s, ssl.SSLSocket) else 0
            if not pending:
                ready, _, _ = select.select([s, wake], [], [], 0.01)
                if wake in ready:
                    try:
                        wake.recv(4096)
                    except OSError:
                        pass
                if s not in ready:
                    continue
            try:
                s.settimeout(0.5)
                piece = s.recv(65536)
            except (socket.timeout, ssl.SSLWantReadError):
                continue
            if not piece:
                return
            buf += piece


# ── HTTP のサーバ ───────────────────────────────────────────────────────────

class HttpServer:
    """指示を受ける HTTP のサーバ。本体の値 v で答えを変える: 7xx は 0.6 秒待ってから答える、8xx は
    初めての識別子なら 0.6 秒待ってから答える(実行に時間がかかる)、5xx は 500、ほかは 200 で
    `{"value": v + 1000}`。Idempotency-Key が同じ要求は、2度目から実行せず、覚えた答えを返す。"""

    def __init__(self, certs=None):
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(n)
                key = self.headers.get("Idempotency-Key")
                try:
                    m = json.loads(body.decode())
                except ValueError:
                    m = {}
                v = int(m.get("value", 0))
                with server.lock:
                    server.requests.append({"key": key, "id": m.get("id"), "value": v, "at": time.monotonic(),
                                            "path": self.path})
                    server.handed[m.get("id")] = server.handed.get(m.get("id"), 0) + 1
                    known = key is not None and key in server.results
                    if not known:
                        server.executed[m.get("id")] = server.executed.get(m.get("id"), 0) + 1
                if 700 <= v < 800 or (800 <= v < 900 and not known):
                    time.sleep(0.6)
                if 500 <= v < 600:
                    code, answer = 500, b'{"error":"no"}'
                else:
                    with server.lock:
                        if known:
                            answer = server.results[key]
                        else:
                            answer = json.dumps({"value": v + 1000}).encode()
                            if key is not None:
                                server.results[key] = answer
                    code = 200
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(answer)))
                    self.end_headers()
                    self.wfile.write(answer)
                    with server.lock:
                        server.answered += 1
                except OSError:
                    with server.lock:
                        server.unanswered += 1

        self.lock = threading.Lock()
        self.requests = []
        self.handed = {}
        self.executed = {}
        self.results = {}
        self.answered = 0
        self.unanswered = 0
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        if certs:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(os.path.join(certs, "leaf.pem"), os.path.join(certs, "leaf.key"))
            self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
        self.url = f"{'https' if certs else 'http'}://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_for(test, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.01)
    return test()


# ── 後退と揺らぎ(仕様 f_backoff、f_jitter と同じ式) ─────────────────────────

def backoff(n):
    return [50, 100, 200, 400][n] if n < 4 else 800


def jitter(x, g, n):
    spread = (((x % 65536) * 31 + (g % 65536)) * 40503) % 65536
    return spread % (backoff(n) // 4 + 1)


# ── WebSocket の試験 ────────────────────────────────────────────────────────

def base_env(ws, http_, path, certs=None, seed=12345, extra=None):
    env = {"UAR_LINK": ws.url, "UAR_HTTP": http_.url, "UAR_TRACE": "1", "UAR_LOG": path, "UAR_SEED": str(seed)}
    if certs and ws.url.startswith("wss"):
        env["UAR_LINK_CA"] = os.path.join(certs, "ca.der")
    if certs and http_.url.startswith("https"):
        env["UAR_HTTP_CA"] = os.path.join(certs, "ca.der")
    env.update(extra or {})
    return env


def fresh(folder, name):
    path = os.path.join(folder, f"uar-feed-{name}.log")
    if os.path.exists(path):
        os.remove(path)
    return path


def finish(binary, shell, path, label):
    status, err = shell.close()
    line = [x for x in err.splitlines() if x.startswith("netshell:")]
    check(f"{label} the run ended with 0", status == 0, line[-1] if line else err.strip()[-300:])
    replay_and_port(binary, path, label)
    return err


def no_escalation(shell):
    return not shell.all(is_event(DECIDED, None, None, None, 2)) and not shell.all(is_event(STOPPED))


def ws_subscribe(binary, scheme, certs, folder):
    label = f"[{scheme} subscribe]"
    ws = WsServer(certs if scheme == "wss" else None)
    hs = HttpServer()
    path = fresh(folder, f"{scheme}-subscribe")
    shell = Shell(binary, env=base_env(ws, hs, path, certs))
    up = shell.until(is_out(LINKED, LINK, 0), 5.0)
    check(f"{label} generation 0 linked", up is not None)
    check(f"{label} the actor subscribed to keys 0 and 1 after linking",
          wait_for(lambda: ws.conns and sorted(ws.conns[0]["subs"]) == [0, 1], 2.0)
          and shell.until(is_out(SEND, LINK, 0, SUB, 0), 1.0) is not None
          and shell.until(is_out(SEND, LINK, 0, SUB, 1), 1.0) is not None,
          str(ws.conns and ws.conns[0]["subs"]))
    ws.set_value(0, 150)
    c0 = shell.until(is_out(COMMAND, CONTROLLER, 0, 0), 2.0)
    d0 = shell.until(is_out(DONE, CONTROLLER, 0, 0), 2.0)
    check(f"{label} a reading over the threshold became a command over HTTP, and it was done",
          c0 is not None and c0["out"][4:] == (0, 150) and d0 is not None and d0["out"][4] == 1150,
          str((c0 and c0["out"], d0 and d0["out"])))
    check(f"{label} the command carried its effect id as Idempotency-Key",
          any(r["key"] == "4-0-0" and r["id"] == "4-0-0" for r in hs.requests), str(hs.requests[:2]))
    ws.set_value(0, 40)
    time.sleep(0.05)
    ws.set_value(0, 160)
    d1 = shell.until(is_out(DONE, CONTROLLER, 0, 1), 2.0)
    check(f"{label} the next crossing was the next command", d1 is not None and d1["out"][4] == 1160,
          str(d1 and d1["out"]))
    time.sleep(1.1)
    pings = shell.all(is_out(PING, LINK, 0))
    check(f"{label} the actor pinged on its own deadline, the server answered, the link stayed",
          len(pings) >= 3 and not shell.all(is_event(EXITED, LINK)) and ws.conns[0]["pings"] >= 3,
          f"{len(pings)} pings out, {ws.conns[0]['pings']} at the server")
    # 購読するキーを変える(外から、間隔役へ)。
    shell.send(inbound(PACER, msg(M_WANT, 1)))
    un = shell.until(is_out(SEND, LINK, 0, UNSUB, 1), 2.0)
    check(f"{label} Want(1) unsubscribed key 1 on the live link",
          un is not None and wait_for(lambda: ws.conns[0]["unsubs"] == [1], 1.0), str(ws.conns[0]["unsubs"]))
    # 切る。再接続し、いまの集まり(キー 0 だけ)を購読し直す。
    mark = shell.mark()
    ws.drop_all()
    lost = shell.until(is_event(EXITED, LINK, 0, 1), 2.0, mark)
    check(f"{label} the drop failed generation 0 with code 1 (peer closed)", lost is not None,
          str(lost and lost["event"]))
    up1 = shell.until(is_out(LINKED, LINK, 1), 3.0)
    check(f"{label} generation 1 linked again", up1 is not None)
    check(f"{label} generation 1 subscribed again to key 0 only",
          wait_for(lambda: len(ws.conns) >= 2 and ws.conns[1]["subs"] == [0], 1.0)
          and not shell.all(is_out(SEND, LINK, 1, SUB, 1)), str([c["subs"] for c in ws.conns]))
    shell.send(inbound(PACER, msg(M_WANT, 3)))
    sub = shell.until(is_out(SEND, LINK, 1, SUB, 1), 2.0)
    check(f"{label} Want(3) subscribed key 1 again", sub is not None and wait_for(lambda: ws.conns[1]["subs"] == [0, 1], 1.0))
    check(f"{label} no escalation", no_escalation(shell))
    finish(binary, shell, path, label)
    ws.stop()
    hs.stop()


def ws_fault(binary, scheme, certs, folder, name, first, extra, want_code, want_gap=None, then=None):
    """接続 0 を `first` の振る舞いにし、世代 0 がコード `want_code` で失敗し、世代 1 が開くことを見る。"""
    label = f"[{scheme} {name}]"
    ws = WsServer(certs if scheme == "wss" else None)
    ws.plan = [first]
    ws.default = dict(then or {})
    hs = HttpServer()
    path = fresh(folder, f"{scheme}-{name}")
    shell = Shell(binary, env=base_env(ws, hs, path, certs, extra=extra))
    up = shell.until(is_out(LINKED, LINK, 0), 5.0)
    lost = shell.until(is_event(EXITED, LINK, 0), 5.0)
    code = lost and lost["event"][3:5]
    check(f"{label} generation 0 failed with code {want_code}", up is not None and code == (1, want_code), str(code))
    if want_gap is not None and up is not None and lost is not None:
        gap = lost["time"] - up["time"]
        check(f"{label} it failed {want_gap[0]}..{want_gap[1]} units after linking", want_gap[0] <= gap <= want_gap[1],
              f"{gap} units")
    up1 = shell.until(is_out(LINKED, LINK, 1), 3.0)
    check(f"{label} generation 1 linked and subscribed again", up1 is not None and
          wait_for(lambda: len(ws.conns) >= 2 and sorted(ws.conns[1]["subs"]) == [0, 1], 1.0))
    if name == "keepalive":
        time.sleep(1.2)
        check(f"{label} generation 1, whose pings are answered, stays",
              not shell.all(is_event(EXITED, LINK, 1)) and len(shell.all(is_out(PING, LINK, 1))) >= 3)
    if name == "oversize":
        big = shell.until(is_out(COMMAND, CONTROLLER, 0, None, 0), 2.0)
        check(f"{label} a 1,000-byte message under the limit was a reading (value 177, a command), no failure",
              big is not None and big["out"][5] == 177 and not shell.all(is_event(EXITED, LINK, 1)),
              str(big and big["out"]))
    check(f"{label} no escalation", no_escalation(shell))
    finish(binary, shell, path, label)
    ws.stop()
    hs.stop()


def ws_backoff(binary, scheme, certs, folder, seed):
    label = f"[{scheme} backoff seed={seed}]"
    ws = WsServer(certs if scheme == "wss" else None)
    ws.plan = [{"drop": 0.2}, {"drop": 0.2}, {"reject": True}, {"drop": 1.3}, {"drop": 0.2}]
    hs = HttpServer()
    path = fresh(folder, f"{scheme}-backoff-{seed}")
    shell = Shell(binary, env=base_env(ws, hs, path, certs, seed=seed))
    up5 = shell.until(is_out(LINKED, LINK, 5), 8.0)
    check(f"{label} generation 5 linked after four drops and a refusal", up5 is not None)
    # 待つ期限はコアの中にあり、出力には出ない。世代の始まり(ログの Start(g, t))から、その世代が
    # 開く(Open)ラウンドの論理時刻までを見る。期限の来たラウンドは、期限の時刻かその直後に行う。
    tries = {1: 0, 2: 1, 3: 2, 4: 0, 5: 1}
    starts = log_starts(path)
    got, want = {}, {}
    for g, n in tries.items():
        o = shell.all(is_out(OPEN, LINK, g))
        got[g] = (o[0]["time"] - starts[g]) if o and g in starts else None
        want[g] = backoff(n) + jitter(seed, g, n)
    check(f"{label} each generation opened after its backoff with the deterministic jitter (reset after 1000 "
          f"units up), within 2 units", all(got[g] is not None and want[g] <= got[g] <= want[g] + 2 for g in tries),
          f"got {got}, want {want}")
    refused = shell.all(is_event(EXITED, LINK, 2))
    check(f"{label} the refused upgrade failed generation 2 with code 6",
          refused and refused[0]["event"][3:5] == (1, 6), str(refused and refused[0]["event"]))
    check(f"{label} no escalation", no_escalation(shell))
    finish(binary, shell, path, label)
    ws.stop()
    hs.stop()
    return got


def ws_suite(binary, scheme, certs, folder):
    ws_subscribe(binary, scheme, certs, folder)
    ws_fault(binary, scheme, certs, folder, "keepalive", {"mute": True}, None, 7, (450, 800))
    # 世代 1 には、上限の内の大きなメッセージを送る。読みになる。
    ws_fault(binary, scheme, certs, folder, "oversize", {"oversize": (0.3, 4096)}, {"UAR_WS_MAX": "1024"}, 5,
             then={"big": (0.2, 1000)})
    ws_fault(binary, scheme, certs, folder, "close", {"close": (0.3, 4001)}, None, 4001)
    a = ws_backoff(binary, scheme, certs, folder, 12345)
    b = ws_backoff(binary, scheme, certs, folder, 999)
    check(f"[{scheme} backoff] another seed gives other delays", a != b, f"{a} and {b}")


# ── HTTP の試験 ─────────────────────────────────────────────────────────────

def once(shell, k, v):
    """高々1回の指示を外から送る。期限は、送り手が付ける時刻 t(殻の論理時刻の見積もり)から数える。"""
    t = shell.now()
    shell.send(inbound(CONTROLLER, msg(M_ONCE, k, v, t)))
    return t


def http_suite(binary, certs, folder):
    label = "[http]"
    ws = WsServer()
    hs = HttpServer()
    path = fresh(folder, "http")
    shell = Shell(binary, env=base_env(ws, hs, path))
    check(f"{label} linked", shell.until(is_out(LINKED, LINK, 0), 5.0) is not None)
    once(shell, 0, 130)
    o = shell.until(is_out(ONCE, CONTROLLER, 0, 0), 2.0)
    d = shell.until(is_out(DONE, CONTROLLER, 0, 0), 2.0)
    check(f"{label} normal: the request was done with the server's value", o is not None and d is not None
          and d["out"][4] == 1130, str(d and d["out"]))
    check(f"{label} an at-most-once request carries no Idempotency-Key",
          hs.requests and hs.requests[0]["key"] is None and hs.requests[0]["id"] == "4-0-0")
    t = once(shell, 0, 730)
    o = shell.until(is_out(ONCE, CONTROLLER, 0, 1), 2.0)
    c = shell.until(is_out(CANCEL, CONTROLLER, 0, 1), 2.0)
    check(f"{label} slow: the core's deadline cancelled the request 200 units after the time it carried",
          o is not None and c is not None and 200 <= c["time"] - t <= 203,
          str(o and c and (c["time"] - t, c["time"] - o["time"])))
    time.sleep(0.8)
    check(f"{label} slow: the late answer was not delivered (the shell aborted the request)",
          not shell.all(is_out(DONE, CONTROLLER, 0, 1)) and not shell.all(is_out(REFUSED, CONTROLLER, 0, 1))
          and any(r["value"] == 730 for r in hs.requests))
    once(shell, 0, 530)
    r = shell.until(is_out(REFUSED, CONTROLLER, 0, 2), 2.0)
    check(f"{label} error status: refused with 500", r is not None and r["out"][4] == 500, str(r and r["out"]))
    # 答えを待つ間に判断役が失敗する。遅れた答えは、終わった世代への結果として捨てられる。
    once(shell, 0, 731)
    shell.until(is_out(ONCE, CONTROLLER, 0, 3), 2.0)
    shell.send(inbound(CONTROLLER, msg(M_CRASH)))
    restarted = shell.until(is_event(RESTARTED, CONTROLLER, 1), 2.0)
    late = shell.until(lambda i: i["kind"] == DISCARDED and i["reply"][0] == CONTROLLER and i["reply"][1] == 0
                       and i["reply"][2][0] == M_RESPONSE and i["reply"][2][1] == 3, 2.0)
    check(f"{label} late: the answer for the ended generation was discarded by the adapter",
          restarted is not None and late is not None and late["reply"][2][2:4] == (200, 1731),
          str(late and late["reply"]))
    once(shell, 0, 140)
    d = shell.until(is_out(DONE, CONTROLLER, 1, 0), 2.0)
    check(f"{label} the new generation numbers its requests from 0", d is not None and d["out"][4] == 1140)
    err = finish(binary, shell, path, label)
    check(f"{label} the shell aborted one request", "aborted=1" in err, [x for x in err.splitlines() if "netshell:" in x])
    hs.stop()
    # 接続を拒まれる。
    label = "[http refused]"
    path = fresh(folder, "http-refused")
    env = base_env(ws, hs, path)
    env["UAR_HTTP"] = f"http://127.0.0.1:{closed_port()}"
    shell = Shell(binary, env=env)
    shell.until(is_out(LINKED, LINK, 0), 5.0)
    once(shell, 0, 150)
    f = shell.until(is_out(FAILED, CONTROLLER, 0, 0), 2.0)
    check(f"{label} connection refused: failed with code 2", f is not None and f["out"][4] == 2, str(f and f["out"]))
    finish(binary, shell, path, label)
    # HTTPS(試験の認証局)。
    label = "[https]"
    hs = HttpServer(certs)
    path = fresh(folder, "https")
    shell = Shell(binary, env=base_env(ws, hs, path, certs))
    shell.until(is_out(LINKED, LINK, 0), 5.0)
    once(shell, 1, 120)
    d = shell.until(is_out(DONE, CONTROLLER, 0, 0), 3.0)
    check(f"{label} a request over TLS was done", d is not None and d["out"][4] == 1120, str(d and d["out"]))
    finish(binary, shell, path, label)
    hs.stop()
    ws.stop()


# ── 落ちた後の復旧 ──────────────────────────────────────────────────────────

def times(items):
    return [i["time"] for i in items if "time" in i]


def crash_case(binary, folder, point, policy):
    """落とす前: 接続の世代 0 が開き、キー 0 と 1 を購読している。`policy` が retry なら、サーバが
    キー 0 の値を 150 にし、判断役が指示(渡し直す扱い、識別子 4-0-0)を出す。once なら、外から
    高々1回の指示(分からないと知らせる扱い)を出す。どちらも、その HTTP の要求が1つ目である。"""
    name = f"{point.replace(':', '-')}-{policy}"
    label = f"[recover {name}]"
    path = fresh(folder, f"recover-{name}")
    ws = WsServer()
    hs = HttpServer()
    env = base_env(ws, hs, path)
    shell = Shell(binary, env={**env, "UAR_CRASH": point})
    check(f"{label} linked before the fall", shell.until(is_out(LINKED, LINK, 0), 5.0) is not None
          and wait_for(lambda: ws.conns and sorted(ws.conns[0]["subs"]) == [0, 1], 2.0))
    if policy == "retry":
        ws.set_value(0, 150)
    else:
        once(shell, 0, 30)
    try:
        status = shell.child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        status = shell.kill()
    with shell.cv:
        while not shell.done:
            shell.cv.wait(1)
    before = list(shell.seen)
    check(f"{label} the shell was killed (SIGKILL)", status == -9, str(status))
    pre = [r[0] for r in log_rounds(path)]
    pre_time = max(times(before), default=0)
    handed_before = hs.handed.get("4-0-0", 0)
    # 起こし直す。
    shell = Shell(binary, env=env)
    rec = shell.until(lambda i: i["kind"] == RECOVERED, 5.0)
    check(f"{label} the shell recovered", rec is not None)
    if rec is None:
        shell.kill()
        ws.stop()
        hs.stop()
        return
    if point.startswith("before-request-sync") and policy == "once":
        # そのラウンドの入力はログに無い。送り手が送り直す。同じ識別子になる。
        time.sleep(0.3)
        once(shell, 0, 30)
    if point.startswith("before-request-sync"):
        shell.until(is_out(ONCE if policy == "once" else COMMAND, CONTROLLER, 0, 0), 3.0)
    want_open = {"before-request-sync": 0, "after-request-sync": 1, "after-request": 1, "at-response": 1,
                 "after-response-sync": 0}[point.split(":")[0]]
    # after-request は HTTP のスレッドが要求を書いた後に落ちる。主スレッドは、たいていそのラウンドの
    # 出力と印をもう書いている(runtime/shell と違い、効果は渡した後に別のスレッドが行う)。どちらもありうる。
    want_unmarked = {"before-request-sync": (0,), "after-request-sync": (1,), "after-request": (0, 1),
                     "at-response": (0,), "after-response-sync": (1,)}[point.split(":")[0]]
    check(f"{label} outstanding effects {want_open} (besides none for the link), last round unmarked {want_unmarked}",
          rec["outstanding"] == want_open and rec["unmarked"] in want_unmarked,
          f"rounds={rec['rounds']} outstanding={rec['outstanding']} retried={rec['retried']} told={rec['told']} "
          f"unmarked={rec['unmarked']} cut={rec['cut']}")
    check(f"{label} the live link generation 0 was told Lost(8), failed and linked again as generation 1",
          rec["cut"] == 0 and shell.until(is_event(EXITED, LINK, 0, 1, 8), 2.0) is not None
          and shell.until(is_out(LINKED, LINK, 1), 3.0) is not None
          and wait_for(lambda: len(ws.conns) >= 2 and sorted(ws.conns[-1]["subs"]) == [0, 1], 1.0),
          str([c["subs"] for c in ws.conns]))
    time.sleep(0.5)
    after = list(shell.seen)
    done = [i for i in after if is_out(DONE, CONTROLLER, 0, 0)(i)]
    unknown = [i for i in after if is_out(UNKNOWN, CONTROLLER, 0, 0)(i)]
    check(f"{label} the logical time did not go back", rec["time"] >= pre_time and
          all(t >= rec["time"] for t in times(after)), f"before {pre_time}, recovered at {rec['time']}")
    p = point.split(":")[0]
    if p == "before-request-sync":
        if policy == "retry":
            # 読みのラウンドは失われた。購読し直した時の最初の値(150)が、同じ指示をもう一度生む。
            check(f"{label} the lost reading came again with the new subscription, the command took the same id",
                  len(done) == 1 and done[0]["out"][4] == 1150 and hs.handed.get("4-0-0") == 1
                  and hs.executed.get("4-0-0") == 1, f"handed {hs.handed.get('4-0-0')}, {[i['out'] for i in done]}")
        else:
            check(f"{label} sent again, the request took the same id and was done once",
                  len(done) == 1 and done[0]["out"][4] == 1030 and hs.handed.get("4-0-0") == 1,
                  f"handed {hs.handed.get('4-0-0')}")
        check(f"{label} nothing was retried or told but the link", rec["retried"] == 0 and rec["told"] == 1)
    elif p == "after-response-sync":
        check(f"{label} the completed request was not sent again", hs.handed.get("4-0-0") == 1 and rec["retried"] == 0,
              f"handed {hs.handed.get('4-0-0')}")
        want = 1150 if policy == "retry" else 1030
        check(f"{label} the Done of the round not marked was handed out again, once",
              len(done) == 1 and done[0]["out"][4] == want and not unknown, str([i["out"] for i in done]))
    elif policy == "retry":
        want_handed = 1 if p == "after-request-sync" else 2
        check(f"{label} retried with the same Idempotency-Key", rec["retried"] == 1 and rec["told"] == 1)
        check(f"{label} the server saw 4-0-0 {want_handed} times and executed it once",
              hs.handed.get("4-0-0") == want_handed and hs.executed.get("4-0-0") == 1,
              f"handed {hs.handed.get('4-0-0')}, executed {hs.executed.get('4-0-0')}")
        check(f"{label} the controller got the result once", len(done) == 1 and done[0]["out"][4] == 1150 and not unknown,
              str([i["out"] for i in done]))
    else:
        want_handed = 0 if p == "after-request-sync" else 1
        check(f"{label} told unknown, nothing retried", rec["retried"] == 0 and rec["told"] == 2)
        check(f"{label} the server saw 4-0-0 {want_handed} times", hs.handed.get("4-0-0", 0) == want_handed,
              f"handed {hs.handed.get('4-0-0', 0)} (before the fall {handed_before})")
        check(f"{label} the controller was told the outcome is unknown, once, and got no result",
              len(unknown) == 1 and not done, str([i["out"] for i in unknown + done]))
    # 続いている: 次の指示は次の通し番号。
    once(shell, 1, 60)
    n = shell.until(is_out(DONE, CONTROLLER, 0, 1), 2.0)
    check(f"{label} the controller goes on with the next number", n is not None and n["out"][4] == 1060,
          str(n and n["out"]))
    status, err = shell.close()
    check(f"{label} the recovered run ended with 0", status == 0, err.strip()[-300:])
    post = [r[0] for r in log_rounds(path)]
    check(f"{label} no logged input was lost", post[:len(pre)] == pre, f"{len(pre)} rounds before, {len(post)} after")
    replay_and_port(binary, path, label)
    ws.stop()
    hs.stop()


def recover_suite(binary, folder):
    for policy in ("retry", "once"):
        for point in ("before-request-sync:1", "after-request-sync:1", "after-request:1", "at-response:1",
                      "after-response-sync:1"):
            crash_case(binary, folder, point, policy)


# ── 時間 ────────────────────────────────────────────────────────────────────

def stats(samples):
    s = sorted(samples)
    if not s:
        return "no samples"
    n = len(s)
    return (f"n={n} median={s[n // 2] * 1e6:.0f}us p99={s[min(n - 1, n * 99 // 100)] * 1e6:.0f}us "
            f"max={s[-1] * 1e6:.0f}us")


def latency_one(binary, folder, name, extra, count=500):
    ws = WsServer()
    hs = HttpServer()
    path = fresh(folder, f"latency-{name}")
    env = base_env(ws, hs, path)
    if extra is None:
        del env["UAR_LOG"]
    else:
        env.update(extra)
    del env["UAR_TRACE"]
    shell = Shell(binary, env=env)
    shell.until(is_out(LINKED, LINK, 0), 5.0)
    wait_for(lambda: ws.conns and sorted(ws.conns[0]["subs"]) == [0, 1], 2.0)
    growth = None
    if extra is not None:
        time.sleep(0.3)
        a, ra = os.path.getsize(path), len(log_rounds(path))
        time.sleep(5.0)
        b, rb = os.path.getsize(path), len(log_rounds(path))
        growth = ((b - a) / 5.0, (rb - ra) / 5.0)
    for i in range(count):
        ws.set_value(0, 10)
        time.sleep(0.002)
        ws.set_value(0, 1000 + i)
        time.sleep(0.008)
    time.sleep(0.5)
    samples = []
    for item in shell.all(is_out(COMMAND, CONTROLLER)):
        v = item["out"][5]
        sent = ws.sent_at.get((0, v))
        if sent is not None:
            samples.append(item["arrived"] - sent)
    status, err = shell.close()
    print(f"latency [{name}] (WebSocket message sent by the server to the command read from the shell): "
          f"{stats(samples)}", flush=True)
    for line in err.splitlines():
        if "sync" in line:
            print(f"  {line}")
    if growth is not None:
        print(f"  log growth with nothing but the keepalive (a ping every 250 units): {growth[1]:.1f} rounds/s, "
              f"{growth[0]:.0f} bytes/s = {growth[0] * 86400 / 1e6:.1f} MB/day", flush=True)
    # 低い値と高い値が同じラウンドに入れば、置換の方針で高い値だけが残り、見張り役は越えたと見ない。
    check(f"[latency {name}] most crossings became commands (the rest were folded by the Latest policy)",
          len(samples) >= count * 0.7, f"{len(samples)} of {count}")
    check(f"[latency {name}] ended with 0", status == 0, err.strip()[-200:])
    if extra is not None:
        replay_and_port(binary, path, f"[latency {name}]")
    ws.stop()
    hs.stop()


def latency_suite(binary, folder):
    latency_one(binary, folder, "no log", None)
    latency_one(binary, folder, "log, default (UAR_SYNC=none, background sync every 1 s)", {})
    latency_one(binary, folder, "log, UAR_SYNC=data", {"UAR_SYNC": "data"})


# ── 止める合図(docs/phase5a.md §17) ──────────────────────────────────────────

SIGNALS = [("TERM", signals.SIGTERM), ("INT", signals.SIGINT), ("HUP", signals.SIGHUP), ("QUIT", signals.SIGQUIT),
           ("PWR", signals.SIGPWR), ("XCPU", signals.SIGXCPU)]
STRACE = shutil.which("strace")


def traced(binary, env, trace):
    """strace の下で殻を起こす(strace が無ければ、そのまま)。殻のプロセスの番号も返す。"""
    if not STRACE:
        shell = Shell(binary, env=env)
        return shell, shell.child.pid
    if os.path.exists(trace):
        os.remove(trace)
    shell = Shell(STRACE, args=("-f", "-q", "--seccomp-bpf", "-o", trace, "-e",
                                "trace=fdatasync,fsync,rt_sigtimedwait,exit_group", "--", binary), env=env)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        try:
            kids = open(f"/proc/{shell.child.pid}/task/{shell.child.pid}/children").read().split()
        except OSError:
            kids = []
        if kids:
            return shell, int(kids[0])
        time.sleep(0.01)
    return shell, None


def trace_lines(trace):
    return open(trace).read().splitlines() if trace and STRACE and os.path.exists(trace) else None


def trace_stop(trace, pid, number, code):
    """合図を受けた後に、主スレッドのログの fdatasync が成功し、その後に exit_group(code) が来たか。"""
    lines = trace_lines(trace)
    if lines is None:
        return None, "no strace"
    got = next((i for i, x in enumerate(lines) if "rt_sigtimedwait" in x and f"= {int(number)} (" in x), None)
    if got is None:
        return False, "the signal was not taken by sigwait"
    synced = next((i for i in range(got, len(lines)) if ("fdatasync" in lines[i] or "fsync" in lines[i])
                   and lines[i].rstrip().endswith("= 0") and lines[i].split()[0] == str(pid)), None)
    ended = next((i for i, x in enumerate(lines) if f"exit_group({code})" in x or f"exit_group({code} <unfinished" in x), None)
    if synced is None:
        return False, "no successful sync on the main thread after the signal"
    if ended is None or ended < synced:
        return False, f"exit_group({code}) missing or before the sync"
    return True, f"{lines[got].strip()[:70]} | {lines[synced].strip()[:50]} | {lines[ended].strip()[:40]}"


def stopped(shell, timeout=10):
    try:
        status = shell.child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        status = shell.kill()
    with shell.cv:
        while not shell.done:
            shell.cv.wait(1)
    return status, shell.err()


def restart_checks(binary, path, label, env, pre, want_open, want_retried, want_told, done_seq, done_value,
                   hs, handed=None, next_seq=None):
    """合図で終わった後に起こし直す。接続の世代 0 に Lost(8) が入り、世代 1 が開いて購読し直し、済んで
    いない効果が扱いどおりになり、次の指示が続き、ログの入力が失われないことを確かめる。"""
    shell = Shell(binary, env=env)
    rec = shell.until(lambda i: i["kind"] == RECOVERED, 5.0)
    check(f"{label} restarted: recovered", rec is not None)
    if rec is None:
        shell.kill()
        return
    check(f"{label} restarted: outstanding {want_open}, retried {want_retried}, told {want_told} (with the link), "
          f"last round marked", rec["outstanding"] == want_open and rec["retried"] == want_retried
          and rec["told"] == want_told and rec["unmarked"] == 0,
          f"rounds={rec['rounds']} outstanding={rec['outstanding']} retried={rec['retried']} told={rec['told']} "
          f"unmarked={rec['unmarked']} cut={rec['cut']}")
    check(f"{label} restarted: link generation 0 told Lost(8), linked again as generation 1 and resubscribed",
          rec["cut"] == 0 and shell.until(is_event(EXITED, LINK, 0, 1, 8), 2.0) is not None
          and shell.until(is_out(LINKED, LINK, 1), 3.0) is not None, f"cut={rec['cut']}")
    time.sleep(0.5)
    if done_value is not None:
        done = shell.all(is_out(DONE, CONTROLLER, 0, done_seq))
        unknown = shell.all(is_out(UNKNOWN, CONTROLLER, 0, done_seq))
        if done_value == "unknown":
            check(f"{label} restarted: the controller was told unknown once, no result", len(unknown) == 1 and not done,
                  str([i["out"] for i in done + unknown]))
        else:
            check(f"{label} restarted: the result came once", len(done) == 1 and done[0]["out"][4] == done_value
                  and not unknown, str([i["out"] for i in done + unknown]))
    if handed is not None:
        check(f"{label} the server saw 4-0-0 {handed[0]} times and executed it {handed[1]}",
              hs.handed.get("4-0-0", 0) == handed[0] and hs.executed.get("4-0-0", 0) == handed[1],
              f"handed {hs.handed.get('4-0-0', 0)}, executed {hs.executed.get('4-0-0', 0)}")
    nxt = next_seq if next_seq is not None else (done_seq + 1 if done_value is not None else 0)
    once(shell, 1, 60)
    n = shell.until(is_out(DONE, CONTROLLER, 0, nxt), 2.0)
    check(f"{label} restarted: the controller goes on with the next number", n is not None and n["out"][4] == 1060,
          str(n and n["out"]))
    status, err = shell.close()
    check(f"{label} restarted: ended with 0", status == 0, err.strip()[-200:])
    post = [r[0] for r in log_rounds(path)]
    check(f"{label} no logged input was lost", post[:len(pre)] == pre, f"{len(pre)} rounds before, {len(post)} after")
    replay_and_port(binary, path, label)


def signal_case(binary, folder, name, number, how):
    """link: 接続が開いていて、何も済んでいないものが無い時。retry、once: HTTP の要求(渡し直す扱い、
    高々1回の扱い)の答えを待つ間。inside: 要求を渡すラウンドの、永続にした後、渡す前(殻が自分に送る)。"""
    label = f"[signal {name} {how}]"
    path = fresh(folder, f"signal-{name}-{how}")
    trace = os.path.join(folder, f"uar-feed-signal-{name}-{how}.trace")
    ws = WsServer()
    hs = HttpServer()
    env = base_env(ws, hs, path)
    first = dict(env)
    if how == "inside":
        first["UAR_CRASH"] = f"after-request-sync:1:{int(number)}"
    shell, pid = traced(binary, first, trace)
    check(f"{label} linked and subscribed", shell.until(is_out(LINKED, LINK, 0), 5.0) is not None
          and wait_for(lambda: ws.conns and sorted(ws.conns[0]["subs"]) == [0, 1], 2.0))
    if how == "retry":
        ws.set_value(0, 850)
        check(f"{label} the command went out and waits for its answer",
              shell.until(is_out(COMMAND, CONTROLLER, 0, 0), 2.0) is not None and wait_for(lambda: hs.handed.get("4-0-0"), 1.0))
    elif how == "once":
        once(shell, 0, 830)
        check(f"{label} the at-most-once request went out and waits for its answer",
              shell.until(is_out(ONCE, CONTROLLER, 0, 0), 2.0) is not None and wait_for(lambda: hs.handed.get("4-0-0"), 1.0))
    elif how == "inside":
        ws.set_value(0, 150)
    if how != "inside":
        time.sleep(0.1)
        os.kill(pid, number)
    status, err = stopped(shell)
    code = 128 + int(number)
    check(f"{label} exit code {code}", status == code, f"{status} {err.strip()[-300:]}")
    check(f"{label} the log was synced at exit", "synced (fdatasync) true" in err, err.strip()[-200:])
    said, detail = trace_stop(trace, pid, number, code)
    if said is not None:
        check(f"{label} strace: the signal, then fdatasync on the main thread, then exit_group", said, detail)
    check(f"{label} the WebSocket server got a close frame 1001 (going away)",
          ws.conns and ws.conns[0].get("client_close") == 1001, str([c.get("client_close") for c in ws.conns]))
    if how == "inside":
        check(f"{label} the round went on after the signal: the request was handed out", hs.handed.get("4-0-0") == 1,
              f"handed {hs.handed.get('4-0-0')}")
    pre = [r[0] for r in log_rounds(path)]
    # 前の実行の要求が、サーバで済むまで待つ(サーバは、済んだ答えだけを識別子で覚える)。
    wait_for(lambda: hs.executed.get("4-0-0", 0) <= hs.answered + hs.unanswered, 1.5)
    env_plain = dict(env)
    if how == "link":
        restart_checks(binary, path, label, env_plain, pre, 0, 0, 1, 0, None, hs)
    elif how == "retry":
        restart_checks(binary, path, label, env_plain, pre, 1, 1, 1, 0, 1850, hs, handed=(2, 1))
    elif how == "once":
        restart_checks(binary, path, label, env_plain, pre, 1, 0, 2, 0, "unknown", hs, handed=(1, 1))
    else:
        restart_checks(binary, path, label, env_plain, pre, 1, 1, 1, 0, 1150, hs, handed=(2, 1))
    ws.stop()
    hs.stop()


def panic_case(binary, folder, where):
    """パニックのフックが、abort の前にログを fdatasync する。起こし直すと、落ちた後と同じに復旧する。"""
    label = f"[panic {where}]"
    path = fresh(folder, f"panic-{where}")
    trace = os.path.join(folder, f"uar-feed-panic-{where}.trace")
    ws = WsServer()
    hs = HttpServer()
    env = base_env(ws, hs, path, extra={"UAR_SYNC_INTERVAL_MS": "0"})
    shell, pid = traced(binary, {**env, "UAR_PANIC": where}, trace)
    check(f"{label} linked and subscribed", shell.until(is_out(LINKED, LINK, 0), 5.0) is not None
          and wait_for(lambda: ws.conns and sorted(ws.conns[0]["subs"]) == [0, 1], 2.0))
    ws.set_value(0, 150)
    check(f"{label} a command was done before the panic", shell.until(is_out(DONE, CONTROLLER, 0, 0), 2.0) is not None)
    time.sleep(0.05)
    shell.send(bytes([0x7E]))
    status, err = stopped(shell, timeout=5)
    check(f"{label} the process ended by SIGABRT", status == -6, f"{status} {err.strip()[-200:]}")
    lines = trace_lines(trace)
    if lines is not None:
        synced = [i for i, x in enumerate(lines) if "fdatasync" in x and x.rstrip().endswith("= 0")]
        aborted = [i for i, x in enumerate(lines) if "--- SIGABRT" in x]
        who = lines[synced[-1]].split()[0] if synced else "?"
        check(f"{label} strace: fdatasync (by thread {who}{', the main thread' if who == str(pid) else ''}) before SIGABRT",
              bool(synced) and bool(aborted) and synced[-1] < aborted[0],
              f"{lines[synced[-1]].strip()[:50] if synced else 'no fdatasync'} | {lines[aborted[0]].strip()[:60] if aborted else 'no SIGABRT'}")
    pre = [r[0] for r in log_rounds(path)]
    restart_checks(binary, path, label, env, pre, 0, 0, 1, 0, None, hs, next_seq=1)
    ws.stop()
    hs.stop()


def signals_suite(binary, folder):
    print(f"note strace: {STRACE or 'not found; checked by the report on stderr only'}", flush=True)
    for name, number in SIGNALS:
        signal_case(binary, folder, name, number, "link")
    for name, number in SIGNALS[:2]:
        for how in ("retry", "once", "inside"):
            signal_case(binary, folder, name, number, how)
    panic_case(binary, folder, "main")
    panic_case(binary, folder, "thread")


def main():
    binary, what = sys.argv[1], sys.argv[2]
    if what == "ws":
        ws_suite(binary, sys.argv[3], sys.argv[4], sys.argv[5])
    elif what == "http":
        http_suite(binary, sys.argv[3], sys.argv[4])
    elif what == "recover":
        recover_suite(binary, sys.argv[3])
    elif what == "latency":
        latency_suite(binary, sys.argv[3])
    elif what == "signals":
        signals_suite(binary, sys.argv[3])
    else:
        print(__doc__)
        sys.exit(2)
    print(f"failures={failures}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
