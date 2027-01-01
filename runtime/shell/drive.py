#!/usr/bin/env python3
"""殻(`uar_shell`)を子プロセスとして駆動する試験と測定(docs/phase5a.md §6、§7)。

  drive.py BINARY t20           期限(T-20): 実時計で、指定した時刻より前に届かない。終わった世代の期限は届かない
  drive.py BINARY t21           効果の往復(T-21): 再起動の前の世代への結果は、新しい世代に届かず、破棄が記録される
  drive.py BINARY log DIR       入力ログと再生(T-22): 記録した実行を再生し、出力が同じかを確かめる
  drive.py BINARY pipe [N [DIR [SYNC [INTERVAL]]]]
                                標準入出力の往復: Echo を送り、その出力を読むまでの時間を N 回測る。
                                DIR があれば入力ログを DIR に書き、SYNC(none(既定)、data、full)で
                                永続にする。INTERVAL は背後の同期の間隔(UAR_SYNC_INTERVAL_MS)
  drive.py BINARY recovery-time LOG
                                すでにあるログ LOG から起こし、復旧の枠が来るまでの時間を測る(LOG は書き換わる)
  drive.py BINARY recover DIR   落ちた後の復旧(docs/phase5a.md §15): 決めた時点で SIGKILL し、起こし
                                直して、ログの入力が失われないこと、状態、効果の扱い、時計を確かめる
  drive.py BINARY signals DIR   止める合図(docs/phase5a.md §17): 各シグナルを、何もしていない時、
                                効果が済んでいない時、ラウンドの途中に送り、終了コード、終わる前の
                                fdatasync(strace があれば)、ログ、起こし直した後の復旧を確かめる。
                                主スレッドが止まっている時の猶予と2つ目の合図、入力を閉じた時も
  drive.py BINARY bgsync DIR    背後の同期のスレッドが、決めた間隔で fdatasync することを strace で見る

枠は「4バイトの長さ(ビッグエンディアン)と本体」である。本体の形は docs/phase5a.md §4 にある。
終了コードは、すべての確認が通れば 0。
"""
import os
import shutil
import signal as signals
import struct
import subprocess
import sys
import time

KEEP, LATEST, DISCARD = 0, 1, 2
ARM, FIRED, ASK, ANSWER, ECHO, CRASH, ASK_ONCE, UNKNOWN = 1, 2, 3, 4, 5, 6, 7, 8
TIMER, RANG, EFFECT, GOT, ECHOED, ONCE, UNKNOWN_OUT = 1, 2, 3, 4, 5, 6, 7
OUT, EVENT, DISCARDED, EFFECT_OUT, RECOVERED = 0x81, 0x82, 0x83, 0x84, 0x86
RESTARTED, STEP_ENDED = 4, 8
UNIT = 0.001  # 論理時刻の1単位は 1 ミリ秒


def msg(kind, a=0, b=0):
    return struct.pack(">BQQ", kind, a, b)


def inbound(worker, m, policy=KEEP, key=0):
    return struct.pack(">BBQQ", 1, policy, key, worker) + m


def reply(worker, generation, m):
    return struct.pack(">BQQ", 2, worker, generation) + m


def frame(body):
    return struct.pack(">I", len(body)) + body


class Shell:
    def __init__(self, binary, args=(), env=None):
        full = dict(os.environ)
        full.update(env or {})
        self.start = time.monotonic()
        self.child = subprocess.Popen([binary, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, bufsize=0, env=full)
        self.to_child = self.child.stdin.fileno()
        self.from_child = self.child.stdout.fileno()
        self.seen = []

    def send(self, body):
        try:
            os.write(self.to_child, frame(body))
        except BrokenPipeError:
            pass

    def read_exact(self, n):
        data = b""
        while len(data) < n:
            piece = os.read(self.from_child, n - len(data))
            if not piece:
                raise EOFError("the shell closed its output")
            data += piece
        return data

    def receive(self):
        (size,) = struct.unpack(">I", self.read_exact(4))
        body = self.read_exact(size)
        return decode(body, time.monotonic() - self.start)

    def until(self, predicate, timeout):
        """`predicate` に合う出力が来るまで読む。読んだものはすべて `seen` に残す。"""
        import select
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.from_child], [], [], left)
            if not ready:
                return None
            item = self.receive()
            self.seen.append(item)
            if predicate(item):
                return item

    def close(self):
        self.send(bytes([3]))
        try:
            rest = self.child.stdout.read()
        except Exception:
            rest = b""
        status = self.child.wait(timeout=10)
        err = self.child.stderr.read().decode()
        return status, err, rest


def decode(body, arrived):
    kind = body[0]
    if kind == EFFECT_OUT:
        k, w, g, a, b = struct.unpack(">BQQQQ", body[1:])
        return {"kind": kind, "effect": (k, w, g, a, b), "arrived": arrived}
    stamp, logical = struct.unpack(">QQ", body[1:17])
    item = {"kind": kind, "stamp": stamp / 1e9, "time": logical, "arrived": arrived}
    rest = body[17:]
    if kind == OUT:
        k, w, g, a, b = struct.unpack(">BQQQQ", rest)
        item.update(out=(k, w, g, a, b))
    elif kind == EVENT:
        tag, *f = struct.unpack(">B8Q", rest)
        item.update(event=(tag, *f))
    elif kind == DISCARDED:
        _, w, g, k, a, b = struct.unpack(">BQQBQQ", rest)
        item.update(reply=(w, g, (k, a, b)))
    elif kind == RECOVERED:
        rounds, outstanding, retried, told, unmarked = struct.unpack(">5Q", rest)
        item.update(rounds=rounds, outstanding=outstanding, retried=retried, told=told, unmarked=unmarked)
    return item


failures = 0


def check(name, ok, detail=""):
    global failures
    print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""))
    if not ok:
        failures += 1


def is_out(k, w=None, g=None, a=None):
    def test(item):
        if item["kind"] != OUT:
            return False
        o = item["out"]
        return o[0] == k and (w is None or o[1] == w) and (g is None or o[2] == g) and (a is None or o[3] == a)
    return test


def t20(binary):
    """T-20: 期限は、指定した論理時刻の実時間より前に届かない。出した世代が終わった期限は届かない。"""
    shell = Shell(binary, env={"UAR_TRACE": "1"})
    dues = [300, 120, 450]
    for d in dues:
        shell.send(inbound(0, msg(ARM, d)))
    # ワーカー 1 の世代 0 が時刻 400 の期限を出し、その前に失敗する。
    shell.send(inbound(1, msg(ARM, 400)))
    shell.send(inbound(1, msg(CRASH)))
    fired = []
    for _ in dues:
        item = shell.until(is_out(RANG, w=0), 2.0)
        check(f"a deadline rang ({len(fired) + 1} of {len(dues)})", item is not None)
        if item is None:
            break
        fired.append(item)
    for item in fired:
        due = item["out"][3]
        check(f"deadline {due}: the logical time is at least the due time", item["time"] >= due,
              f"logical {item['time']}")
        check(f"deadline {due}: not before its real time in the shell", item["stamp"] >= due * UNIT,
              f"shell clock {item['stamp'] * 1000:.3f} ms")
        check(f"deadline {due}: not before its real time at the driver", item["arrived"] >= due * UNIT,
              f"arrived {item['arrived'] * 1000:.3f} ms after the start, late by {(item['arrived'] - due * UNIT) * 1000:.3f} ms")
        check(f"deadline {due}: for the generation that asked", item["out"][2] == 0)
    check("the deadlines rang in the order of their times", [i["out"][3] for i in fired] == sorted(dues),
          str([i["out"][3] for i in fired]))
    # ワーカー 1 の世代 0 の期限は、時刻 400 を過ぎても届かない。
    shell.until(lambda item: False, 0.35)
    restarted = [i for i in shell.seen if i["kind"] == EVENT and i["event"][0] == RESTARTED and i["event"][1] == 1]
    check("worker 1 was restarted (generation 1)", any(i["event"][2] == 1 for i in restarted))
    late = [i for i in shell.seen if is_out(RANG, w=1)(i)]
    check("the deadline of the ended generation did not ring", not late, str([i["out"] for i in late]))
    status, err, _ = shell.close()
    check("exit status 0 when the input closes", status == 0, f"{status} {err.strip()}")


def t21(binary):
    """T-21: 効果を要求した世代が、結果が返る前に再起動される。結果は新しい世代に届かない。"""
    delay = 200
    shell = Shell(binary, env={"UAR_TRACE": "1", "UAR_EFFECT_DELAY_MS": str(delay)})
    shell.send(inbound(0, msg(ASK, 7)))
    shell.send(inbound(1, msg(ASK, 8)))
    shell.send(inbound(0, msg(CRASH)))
    got = shell.until(is_out(GOT, w=1), 2.0)
    check("the live generation got its result", got is not None and got["out"][1:] == (1, 0, 0, 8),
          str(got and got["out"]))
    if got:
        check("the result came after the effect's delay", got["arrived"] >= delay / 1000,
              f"{got['arrived'] * 1000:.1f} ms")
    gone = shell.until(lambda item: item["kind"] == DISCARDED, 1.0)
    check("the result for the ended generation was discarded", gone is not None and gone["reply"] == (0, 0, (ANSWER, 0, 7)),
          str(gone and gone["reply"]))
    shell.until(lambda item: False, 0.2)
    wrong = [i for i in shell.seen if is_out(GOT, w=0)(i)]
    check("no result reached worker 0's new generation", not wrong, str([i["out"] for i in wrong]))
    steps = [i for i in shell.seen if i["kind"] == EVENT and i["event"][0] == 7 and i["event"][1] == 0 and i["event"][2] == 1]
    check("worker 0's generation 1 took no message", all(i["event"][3] == 0 for i in steps),
          str([i["event"] for i in steps]))
    # 新しい世代の効果は、その世代に届く。
    shell.send(inbound(0, msg(ASK, 9)))
    again = shell.until(is_out(GOT, w=0), 2.0)
    check("a result for the new generation reached it", again is not None and again["out"][1:] == (0, 1, 0, 9),
          str(again and again["out"]))
    status, err, _ = shell.close()
    check("exit status 0 when the input closes", status == 0, f"{status} {err.strip()}")


def t22(binary, folder):
    """T-22: 記録した入力ログを再生すると、ラウンドごとの出力、破棄、観測イベントが同じになる。"""
    path = os.path.join(folder, "uar-shell.log")
    if os.path.exists(path):
        os.remove(path)  # すでにあるログは、殻が復旧で読む
    shell = Shell(binary, env={"UAR_LOG": path, "UAR_EFFECT_DELAY_MS": "30"})
    for v in range(20):
        shell.send(inbound(v % 2, msg(ECHO, v)))
    shell.send(inbound(0, msg(ARM, 80)))
    shell.send(inbound(1, msg(ASK, 5)))
    shell.send(inbound(0, msg(ASK, 6)))
    shell.send(inbound(0, msg(CRASH)))
    for v in range(8):
        shell.send(inbound(1, msg(ECHO, 100 + v), policy=LATEST, key=1))
    shell.until(is_out(GOT, w=1), 2.0)
    shell.until(lambda item: False, 0.2)
    status, err, _ = shell.close()
    check("the recorded run ended with 0", status == 0, f"{status} {err.strip()}")
    size = os.path.getsize(path)
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
    line = result.stderr.strip()
    check("the replay ended with 0", result.returncode == 0, line)
    check("every round of the replay gave the same outputs", "mismatched=0" in line and "rounds=0" not in line, line)
    print(f"note the log has {size} bytes")
    # 出力を1バイト誤らせたログは、不一致になる。
    data = bytearray(open(path, "rb").read())
    at = data.find(bytes([0x91]))  # 最初の外界への出力の本体
    while at >= 0 and not (at >= 4 and struct.unpack(">I", data[at - 4:at])[0] == 34):
        at = data.find(bytes([0x91]), at + 1)
    check("the log has an output to change", at >= 0)
    if at >= 0:
        data[at + 33] ^= 1
        wrong = os.path.join(folder, "uar-shell-changed.log")
        open(wrong, "wb").write(data)
        result = subprocess.run([binary, "replay", wrong], capture_output=True, text=True, timeout=60)
        check("a log with a changed output does not replay the same", "mismatched=1" in result.stderr, result.stderr.strip())


def pipe(binary, rounds, folder=None, sync="none", interval=None):
    """殻の標準入出力の往復: Echo を1つ送り、その出力を読み終えるまで。`folder` があれば、入力ログを
    書き、各ラウンドの入力を `sync` の方法で永続にしてから出力を渡す(先に書く規則)。"""
    env = {}
    if folder:
        path = os.path.join(folder, f"uar-shell-pipe-{sync}.log")
        if os.path.exists(path):
            os.remove(path)
        env = {"UAR_LOG": path, "UAR_SYNC": sync}
        if interval is not None:
            env["UAR_SYNC_INTERVAL_MS"] = str(interval)
    shell = Shell(binary, env=env)
    warm_up = 1000
    samples = []
    for i in range(warm_up + rounds):
        start = time.perf_counter_ns()
        shell.send(inbound(0, msg(ECHO, i)))
        item = shell.receive()
        done = time.perf_counter_ns()
        if item["kind"] != OUT or item["out"] != (ECHOED, 0, 0, i, 0):
            print("FAIL unexpected output", item)
            sys.exit(1)
        if i >= warm_up:
            samples.append(done - start)
    status, err, _ = shell.close()
    samples.sort()
    n = len(samples)
    at = lambda q: samples[min(n - 1, n * q // 1000)] / 1000
    what = f"log, sync {sync}, interval {interval if interval is not None else 'default'}" if folder else "no log"
    print(f"shell pipe round trip (one Echo in, its output out; {what}): n={n} median={at(500):.2f}us "
          f"p99={at(990):.2f}us p99.9={at(999):.2f}us max={samples[-1] / 1000:.2f}us "
          f"mean={sum(samples) / n / 1000:.2f}us")
    for line in err.strip().splitlines():
        print("note " + line)
    check("exit status 0", status == 0, f"{status} {err.strip()}")


# ── 落ちた後の復旧(docs/phase5a.md §15) ────────────────────────────────────


class Executor:
    """殻の外の、偽の効果の実行者。効果の識別子 (位置, 世代, 通し番号) ごとに、渡された回数と、実行した
    回数を数える。同じ識別子の2度目からは実行せず、覚えた結果を返す(識別子で重複を弾く)。殻が落ちても
    残る。"""

    def __init__(self):
        self.handed = {}
        self.executed = {}
        self.results = {}

    def serve(self, shell, item):
        kind, w, g, s, n = item["effect"]
        key = (w, g, s)
        self.handed[key] = self.handed.get(key, 0) + 1
        if key not in self.results:
            self.executed[key] = self.executed.get(key, 0) + 1
            self.results[key] = n + 1000
        shell.send(reply(w, g, msg(ANSWER, s, self.results[key])))


def serving(shell, executor, predicate, timeout):
    """`predicate` に合う出力が来るまで読み、効果の要求が来れば実行して結果を返す。"""
    def test(item):
        if item["kind"] == EFFECT_OUT:
            executor.serve(shell, item)
        return predicate(item)
    return shell.until(test, timeout)


def is_event(tag, a=None, b=None):
    return lambda item: item["kind"] == EVENT and item["event"][0] == tag and \
        (a is None or item["event"][1] == a) and (b is None or item["event"][2] == b)


def logged_rounds(path):
    """入力ログの、完全に書かれたラウンドの入力(本体の列)の列。"""
    data = open(path, "rb").read()
    bodies, at = [], 0
    while at + 4 <= len(data):
        (size,) = struct.unpack(">I", data[at:at + 4])
        if at + 4 + size > len(data):
            break
        bodies.append(data[at + 4:at + 4 + size])
        at += 4 + size
    rounds, i = [], 0
    while i < len(bodies) and bodies[i][0] == 0x52:
        nr, ni = struct.unpack(">QQ", bodies[i][9:25])
        if i + 1 + nr + ni > len(bodies):
            break
        rounds.append(bodies[i:i + 1 + nr + ni])
        i += 1 + nr + ni
        while i < len(bodies) and bodies[i][0] != 0x52:
            i += 1
    return rounds


def wait_gone(shell, executor, timeout=5.0):
    """殻が(SIGKILL で)終わるまで、効果の要求に答えながら待つ。終了コードを返す。"""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if shell.child.poll() is not None:
            break
        try:
            serving(shell, executor, lambda item: False, 0.05)
        except EOFError:
            break
    try:
        return shell.child.wait(timeout=max(0.1, end - time.monotonic()))
    except subprocess.TimeoutExpired:
        shell.child.kill()
        return None


def times(items):
    return [i["time"] for i in items if "time" in i]


def crash_case(binary, folder, point, policy):
    """決めた時点 `point` で落とし、起こし直す。落とす前のラウンドは、ワーカー 0 の効果(Ask 10)とその
    結果、ワーカー 0 の失敗(世代 1 になる)、ワーカー 1 への `policy`(Ask か AskOnce)の 30 である。
    ログを永続にするのは、1 Ask のラウンド、2 その結果のラウンド、3 失敗のラウンド、4 `policy` の
    ラウンド、5 その結果のラウンドの順。効果の要求は、1 Ask 10、2 `policy` 30 である。"""
    name = f"{point.replace(':', '-')}-{'retry' if policy == ASK else 'once'}"
    path = os.path.join(folder, f"uar-recover-{name}.log")
    if os.path.exists(path):
        os.remove(path)
    label = f"[{name}]"
    ex = Executor()
    env = {"UAR_LOG": path, "UAR_EFFECTS": "stdout", "UAR_TRACE": "1"}
    shell = Shell(binary, env={**env, "UAR_CRASH": point})
    shell.send(inbound(0, msg(ASK, 10)))
    got = serving(shell, ex, is_out(GOT, w=0), 2.0)
    check(f"{label} worker 0 got its result before the fall", got is not None and got["out"][1:4] == (0, 0, 0))
    shell.send(inbound(0, msg(CRASH)))
    check(f"{label} worker 0 was restarted before the fall", shell.until(is_event(4, 0, 1), 2.0) is not None)
    shell.send(inbound(1, msg(policy, 30)))
    status = wait_gone(shell, ex)
    before = list(shell.seen)
    check(f"{label} the shell was killed (SIGKILL)", status == -9, str(status))
    pre = logged_rounds(path)
    pre_time = max(times(before), default=0)
    # 起こし直す。
    shell = Shell(binary, env=env)
    rec = serving(shell, ex, lambda item: item["kind"] == RECOVERED, 3.0)
    check(f"{label} the shell recovered", rec is not None)
    if rec is None:
        shell.child.kill()
        return
    key = (1, 0, 0)
    serving(shell, ex, lambda item: False, 0.4)
    after = list(shell.seen)
    got1 = [i for i in after if is_out(GOT, w=1)(i)]
    unknown = [i for i in after if is_out(UNKNOWN_OUT, w=1)(i)]
    check(f"{label} the logical time did not go back", rec["time"] >= pre_time and
          all(t >= rec["time"] for t in times(after)), f"before {pre_time}, recovered at {rec['time']}")
    want_open = {"before-sync:4": 0, "after-sync:4": 1, "after-effect:2": 1, "at-reply:2": 1, "after-sync:5": 0}[point]
    want_unmarked = {"before-sync:4": 0, "after-sync:4": 1, "after-effect:2": 1, "at-reply:2": 0, "after-sync:5": 1}[point]
    check(f"{label} outstanding effects {want_open}, last round handed out unknown {want_unmarked}",
          rec["outstanding"] == want_open and rec["unmarked"] == want_unmarked,
          f"rounds={rec['rounds']} outstanding={rec['outstanding']} retried={rec['retried']} told={rec['told']} "
          f"unmarked={rec['unmarked']}")
    if point == "before-sync:4":
        # そのラウンドの入力はログに無い。外界へは何も渡っていない。送り手が送り直す。
        check(f"{label} the effect of the lost round was never handed out", ex.handed.get(key, 0) == 0)
        check(f"{label} nothing for worker 1 after recovery", not got1 and not unknown)
        shell.send(inbound(1, msg(policy, 30)))
        again = serving(shell, ex, lambda item: is_out(GOT, w=1)(item), 2.0)
        check(f"{label} sent again, the input takes the same effect id", again is not None and again["out"][1:4] == (1, 0, 0))
    elif point == "after-sync:5":
        # 結果はログにある。効果は済んでいて、渡し直さない。渡し終えたか分からない Got をもう一度出す。
        check(f"{label} the completed effect was not handed out again", ex.handed.get(key) == 1 and ex.executed.get(key) == 1,
              f"handed {ex.handed.get(key)}, executed {ex.executed.get(key)}")
        check(f"{label} nothing retried, no unknown", rec["retried"] == 0 and rec["told"] == 0 and not unknown)
        check(f"{label} the Got of the round not marked was handed out again", len(got1) == 1 and got1[0]["out"][4] == 1030,
              str([i["out"] for i in got1]))
    elif policy == ASK:
        # 渡し直す: 同じ識別子。外の実行者は識別子で重複を弾き、1回だけ実行する。
        check(f"{label} retried with the same effect id", rec["retried"] == 1 and rec["told"] == 0)
        want_handed = 1 if point == "after-sync:4" else 2
        check(f"{label} the executor saw id {key} {want_handed} times and executed it once",
              ex.handed.get(key) == want_handed and ex.executed.get(key) == 1,
              f"handed {ex.handed.get(key)}, executed {ex.executed.get(key)}")
        check(f"{label} worker 1 got the result once, for its generation", len(got1) == 1 and got1[0]["out"][1:5] == (1, 0, 0, 1030),
              str([i["out"] for i in got1]))
        check(f"{label} no unknown", not unknown)
    else:
        # 高々1回: 渡し直さず、世代へ Unknown を入れる。外の実行者は識別子を高々1回見る。
        check(f"{label} told unknown, nothing retried", rec["retried"] == 0 and rec["told"] == 1)
        want_handed = 0 if point == "after-sync:4" else 1
        check(f"{label} the executor saw id {key} {want_handed} times", ex.handed.get(key, 0) == want_handed and
              ex.executed.get(key, 0) == want_handed, f"handed {ex.handed.get(key, 0)}, executed {ex.executed.get(key, 0)}")
        check(f"{label} worker 1 was told the outcome is unknown, once", len(unknown) == 1 and unknown[0]["out"][1:4] == (1, 0, 0),
              str([i["out"] for i in unknown]))
        check(f"{label} no result reached worker 1", not got1)
    # 状態が続いている: ワーカー 0 は世代 1 の最初の効果、ワーカー 1 は通し番号 1。
    shell.send(inbound(0, msg(ASK, 50)))
    e0 = serving(shell, ex, is_out(GOT, w=0), 2.0)
    check(f"{label} worker 0 goes on in generation 1", e0 is not None and e0["out"][1:4] == (0, 1, 0), str(e0 and e0["out"]))
    shell.send(inbound(1, msg(ASK, 60)))
    e1 = serving(shell, ex, is_out(GOT, w=1, a=1), 2.0)
    check(f"{label} worker 1's next effect has the next number", e1 is not None and e1["out"][1:4] == (1, 0, 1),
          str(e1 and e1["out"]))
    status, err, _ = shell.close()
    check(f"{label} the recovered run ended with 0", status == 0, f"{status} {err.strip()}")
    post = logged_rounds(path)
    check(f"{label} no logged input was lost (the rounds logged before the fall begin the log)",
          post[:len(pre)] == pre, f"{len(pre)} rounds before, {len(post)} after")
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
    line = result.stderr.strip()
    check(f"{label} the whole log replays the same", result.returncode == 0 and "mismatched=0" in line, line)


def crash_twice(binary, folder):
    """渡し直した効果を渡した後で、もう一度落とす。3つ目のプロセスが、また同じ識別子で渡し直す。"""
    path = os.path.join(folder, "uar-recover-twice.log")
    if os.path.exists(path):
        os.remove(path)
    ex = Executor()
    env = {"UAR_LOG": path, "UAR_EFFECTS": "stdout"}
    shell = Shell(binary, env={**env, "UAR_CRASH": "after-effect:1"})
    shell.send(inbound(1, msg(ASK, 30)))
    first = wait_gone(shell, ex)
    shell = Shell(binary, env={**env, "UAR_CRASH": "after-effect:1"})
    second = wait_gone(shell, ex)
    shell = Shell(binary, env=env)
    rec = serving(shell, ex, lambda item: item["kind"] == RECOVERED, 3.0)
    got = serving(shell, ex, is_out(GOT, w=1), 2.0)
    key = (1, 0, 0)
    check("[twice] killed twice", first == -9 and second == -9, f"{first} {second}")
    check("[twice] the third process retried the same id", rec is not None and rec["retried"] == 1)
    check("[twice] the executor saw the id 3 times and executed it once", ex.handed.get(key) == 3 and ex.executed.get(key) == 1,
          f"handed {ex.handed.get(key)}, executed {ex.executed.get(key)}")
    check("[twice] worker 1 got its result", got is not None and got["out"][1:5] == (1, 0, 0, 1030), str(got and got["out"]))
    status, err, _ = shell.close()
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
    check("[twice] ended with 0 and the log replays the same", status == 0 and "mismatched=0" in result.stderr,
          f"{status} {result.stderr.strip()}")


def crash_clock(binary, folder):
    """期限を待つ間に、外から SIGKILL する。起こし直した後、論理時刻はログの最後から続き、期限は
    その時刻より前に届かない。"""
    path = os.path.join(folder, "uar-recover-clock.log")
    if os.path.exists(path):
        os.remove(path)
    env = {"UAR_LOG": path, "UAR_EFFECTS": "stdout"}
    shell = Shell(binary, env=env)
    shell.send(inbound(1, msg(ARM, 400)))
    shell.send(inbound(0, msg(ECHO, 1)))
    shell.until(is_out(ECHOED), 1.0)
    time.sleep(0.15)
    shell.child.kill()
    shell.child.wait()
    before = max(times(shell.seen), default=0)
    down = time.monotonic()
    time.sleep(0.2)
    shell = Shell(binary, env=env)
    rec = shell.until(lambda item: item["kind"] == RECOVERED, 3.0)
    rang = shell.until(is_out(RANG, w=1), 2.0)
    check("[clock] recovered", rec is not None)
    if rec is None or rang is None:
        check("[clock] the deadline rang after recovery", False)
        shell.child.kill()
        return
    check("[clock] the logical time goes on from the log", rec["time"] >= before, f"before {before}, recovered at {rec['time']}")
    check("[clock] the deadline rang at logical time 400 or later, once", rang["time"] >= 400 and
          len([i for i in shell.seen if is_out(RANG)(i)]) == 1, f"logical {rang['time']}")
    real = rang["arrived"]
    check("[clock] not before 400 - (the recovered time) of real time after the restart",
          real >= (400 - rec["time"]) * UNIT, f"{real * 1000:.1f} ms after the restart, recovered at {rec['time']}, "
          f"{(time.monotonic() - down) * 1000:.0f} ms since the fall")
    status, err, _ = shell.close()
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
    check("[clock] ended with 0 and the log replays the same", status == 0 and "mismatched=0" in result.stderr,
          f"{status} {result.stderr.strip()}")


def recovery_time(binary, path):
    """すでにあるログから起こし、復旧の枠が来るまでの時間。ログは、復旧の後のラウンドの分だけ伸びる。"""
    rounds = len(logged_rounds(path))
    size = os.path.getsize(path)
    start = time.monotonic()
    shell = Shell(binary, env={"UAR_LOG": path, "UAR_EFFECTS": "stdout"})
    rec = shell.until(lambda item: item["kind"] == RECOVERED, 600.0)
    took = time.monotonic() - start
    status, err, _ = shell.close()
    check("recovered", rec is not None and status == 0, f"{status} {err.strip()}")
    print(f"recovery from a log of {rounds} rounds ({size} bytes): {took * 1000:.1f} ms to the recovered frame")


def recover(binary, folder):
    for policy in (ASK, ASK_ONCE):
        for point in ("before-sync:4", "after-sync:4", "after-effect:2", "at-reply:2", "after-sync:5"):
            crash_case(binary, folder, point, policy)
    crash_twice(binary, folder)
    crash_clock(binary, folder)


# ── 止める合図(docs/phase5a.md §17) ──────────────────────────────────────────

SIGNALS = [("TERM", signals.SIGTERM), ("INT", signals.SIGINT), ("HUP", signals.SIGHUP), ("QUIT", signals.SIGQUIT),
           ("PWR", signals.SIGPWR), ("XCPU", signals.SIGXCPU)]
FORCED = 65
STRACE = shutil.which("strace")


class Traced(Shell):
    """strace の下で殻を起こす(strace が無ければ、そのまま)。`pid` は殻のプロセスの番号。"""

    def __init__(self, binary, env, trace):
        self.trace = trace if STRACE else None
        if self.trace:
            if os.path.exists(trace):
                os.remove(trace)
            super().__init__(STRACE, args=("-f", "-q", "-o", trace, "-e",
                                           "trace=fdatasync,fsync,rt_sigtimedwait,exit_group", "--", binary), env=env)
            self.pid = None
            end = time.monotonic() + 5
            while self.pid is None and time.monotonic() < end:
                try:
                    kids = open(f"/proc/{self.child.pid}/task/{self.child.pid}/children").read().split()
                except OSError:
                    kids = []
                if kids:
                    self.pid = int(kids[0])
                else:
                    time.sleep(0.01)
        else:
            super().__init__(binary, env=env)
            self.pid = self.child.pid

    def signal(self, number):
        os.kill(self.pid, number)


def trace_says(trace, pid, number, code, main_only=True):
    """strace の記録で、合図を受けた(`rt_sigtimedwait` が番号を返した)後に、ログの fdatasync(か fsync)
    が成功し、その後に `exit_group(code)` が来たか。`main_only` なら、同期は主スレッド(番号 `pid`)の
    もの。合図が無ければ(`number` が None)、最初の同期から。"""
    if not trace or not os.path.exists(trace):
        return None, "no strace"
    lines = open(trace).read().splitlines()
    got = 0 if number is None else None
    for i, line in enumerate(lines):
        if number is not None and got is None and "rt_sigtimedwait" in line and f"= {int(number)} (" in line:
            got = i
    if got is None:
        return False, "the signal was not taken by sigwait"
    synced = None
    for i in range(got, len(lines)):
        line = lines[i]
        if ("fdatasync" in line or "fsync" in line) and line.rstrip().endswith("= 0") and \
                (not main_only or line.split()[0] == str(pid)):
            synced = i
            break
    ended = [i for i, line in enumerate(lines) if f"exit_group({code})" in line or f"exit_group({code} <unfinished" in line]
    if synced is None:
        return False, "no successful sync after the signal"
    if not ended or ended[0] < synced:
        return False, f"exit_group({code}) missing or before the sync"
    return True, f"{lines[got].strip()[:80]} | {lines[synced].strip()[:60]} | {lines[ended[0]].strip()[:40]}"


def wait_exit(shell, executor=None, timeout=10.0):
    """殻が終わるまで、出力を読みながら待つ(効果の要求は、`executor` があれば実行する)。"""
    end = time.monotonic() + timeout
    while time.monotonic() < end and shell.child.poll() is None:
        try:
            if executor:
                serving(shell, executor, lambda item: False, 0.05)
            else:
                shell.until(lambda item: False, 0.05)
        except EOFError:
            break
    try:
        status = shell.child.wait(timeout=max(0.1, end - time.monotonic()))
    except subprocess.TimeoutExpired:
        shell.child.kill()
        status = None
    return status, shell.child.stderr.read().decode(errors="replace")


def replays_clean(binary, path):
    result = subprocess.run([binary, "replay", path], capture_output=True, text=True, timeout=60)
    line = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else ""
    return result.returncode == 0 and "mismatched=0" in line, line


def after_stop(binary, path, label, ex, pre, want_open, policy=None, w=1, want_unmarked=0):
    """合図で終わった後に起こし直す。復旧し、済んでいない効果と印の数が期待どおりで、状態が続き、
    ログの入力が失われないことを確かめる。"""
    env = {"UAR_LOG": path, "UAR_EFFECTS": "stdout", "UAR_TRACE": "1"}
    shell = Shell(binary, env=env)
    rec = serving(shell, ex, lambda item: item["kind"] == RECOVERED, 3.0)
    check(f"{label} restarted: recovered", rec is not None)
    if rec is None:
        shell.child.kill()
        return
    check(f"{label} restarted: outstanding effects {want_open}, last round unmarked {want_unmarked}",
          rec["outstanding"] == want_open and rec["unmarked"] == want_unmarked,
          f"rounds={rec['rounds']} outstanding={rec['outstanding']} retried={rec['retried']} told={rec['told']} "
          f"unmarked={rec['unmarked']}")
    if policy is not None:
        serving(shell, ex, lambda item: False, 0.4)
        got = [i for i in shell.seen if is_out(GOT, w=w)(i)]
        unknown = [i for i in shell.seen if is_out(UNKNOWN_OUT, w=w)(i)]
        if policy == ASK_ONCE:
            check(f"{label} restarted: told unknown once, nothing retried, no result",
                  rec["told"] == 1 and rec["retried"] == 0 and len(unknown) == 1 and not got,
                  str([i["out"] for i in got + unknown]))
        else:
            check(f"{label} restarted: retried with the same id, the result came once",
                  rec["retried"] == 1 and len(got) == 1 and not unknown, str([i["out"] for i in got + unknown]))
    # 状態が続いている: ワーカー 0 の次の効果は、次の通し番号。
    shell.send(inbound(0, msg(ASK, 50)))
    e0 = serving(shell, ex, lambda item: is_out(GOT, w=0)(item) and item["out"][4] == 1050, 2.0)
    check(f"{label} restarted: worker 0 goes on with its next effect number", e0 is not None and e0["out"][3] >= 1,
          str(e0 and e0["out"]))
    status, err, _ = shell.close()
    check(f"{label} restarted: ended with 0", status == 0, f"{status} {err.strip()[-200:]}")
    post = logged_rounds(path)
    check(f"{label} no logged input was lost", post[:len(pre)] == pre, f"{len(pre)} rounds before, {len(post)} after")
    ok, line = replays_clean(binary, path)
    check(f"{label} the whole log replays the same", ok, line)


def stop_case(binary, folder, name, number, how, policy=None):
    """合図 `number` を `how` の時に送る。idle: 何もしていない時。open: 効果を渡して、結果を返さない時。
    inside: ラウンドの途中(永続にした後、効果を渡す前。殻が自分に送る)。"""
    label = f"[signal {name} {how}{'' if policy is None else ' ' + ('retry' if policy == ASK else 'once')}]"
    path = os.path.join(folder, f"uar-signal-{name}-{how}.log")
    trace = os.path.join(folder, f"uar-signal-{name}-{how}.trace")
    if os.path.exists(path):
        os.remove(path)
    ex = Executor()
    env = {"UAR_LOG": path, "UAR_EFFECTS": "stdout", "UAR_TRACE": "1"}
    if how == "inside":
        env["UAR_CRASH"] = f"after-sync:1:{int(number)}"
    shell = Traced(binary, env, trace)
    if how == "inside":
        # 1 回目の永続は Ask(10) のラウンド。その後、効果を渡す前に合図が届く。
        shell.send(inbound(0, msg(ASK, 10)))
        handed = shell.until(lambda item: item["kind"] == EFFECT_OUT, 3.0)
        check(f"{label} the round went on after the signal: its effect was handed out", handed is not None)
    else:
        shell.send(inbound(0, msg(ECHO, 1)))
        shell.until(is_out(ECHOED), 2.0)
        shell.send(inbound(0, msg(ASK, 10)))
        got = serving(shell, ex, is_out(GOT, w=0), 2.0)
        check(f"{label} worker 0 got its result before the signal", got is not None)
        if how == "open":
            shell.send(inbound(1, msg(policy, 30)))
            handed = shell.until(lambda item: item["kind"] == EFFECT_OUT and item["effect"][1] == 1, 2.0)
            check(f"{label} the effect for worker 1 was handed out and left without a result", handed is not None)
        time.sleep(0.2)
        shell.signal(number)
    # strace の下では、strace が殻の終了コードで終わる。
    status, err = wait_exit(shell)
    check(f"{label} exit code {128 + int(number)}", status == 128 + int(number), f"{status} {err.strip()[-300:]}")
    check(f"{label} the shell synced the log at exit", "synced (fdatasync) true" in err, err.strip()[-200:])
    said, detail = trace_says(shell.trace, shell.pid, number, 128 + int(number))
    if said is not None:
        check(f"{label} strace: the signal, then fdatasync on the main thread, then exit_group", said, detail)
    pre = logged_rounds(path)
    ok, line = replays_clean(binary, path)
    check(f"{label} the log is a valid prefix: every round marked, replays the same", ok, line)
    if how == "open":
        after_stop(binary, path, label, ex, pre, 1, policy, w=1)
    elif how == "inside":
        after_stop(binary, path, label, ex, pre, 1, ASK, w=0)
    else:
        after_stop(binary, path, label, ex, pre, 0)


def forced_case(binary, folder, second):
    """主スレッドが標準出力への書き込みで止まっている時(読み手が読まない)。猶予が過ぎるか、2つ目の合図で、
    合図のスレッドがログを fdatasync して 65 で終わる。"""
    name = "second" if second else "grace"
    label = f"[signal forced {name}]"
    path = os.path.join(folder, f"uar-signal-forced-{name}.log")
    trace = os.path.join(folder, f"uar-signal-forced-{name}.trace")
    if os.path.exists(path):
        os.remove(path)
    env = {"UAR_LOG": path, "UAR_EFFECTS": "stdout", "UAR_STOP_GRACE_MS": "0" if second else "300"}
    shell = Traced(binary, env, trace)
    # 標準出力の管を小さくし(4,096 バイト)、読まずに Echo を送り続けて、主スレッドを書き込みで止める。
    import fcntl
    fcntl.fcntl(shell.from_child, fcntl.F_SETPIPE_SZ, 4096)
    for i in range(400):
        shell.send(inbound(0, msg(ECHO, i)))
        if i % 20 == 19:
            time.sleep(0.005)
    time.sleep(0.5)
    blocked = open(f"/proc/{shell.pid}/task/{shell.pid}/wchan").read().strip() if os.path.exists(f"/proc/{shell.pid}") else "?"
    print(f"note {label} the main thread waits in {blocked}")
    start = time.monotonic()
    shell.signal(signals.SIGTERM)
    if second:
        time.sleep(0.3)
        check(f"{label} still running while the main thread is blocked", shell.child.poll() is None)
        shell.signal(signals.SIGINT)
    try:
        status = shell.child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        shell.child.kill()
        status = None
    took = time.monotonic() - start
    err = shell.child.stderr.read().decode(errors="replace")
    check(f"{label} exit code {FORCED} after {took * 1000:.0f} ms", status == FORCED, f"{status} {err.strip()[-300:]}")
    why = "a second signal 2" if second else "the grace period ended"
    check(f"{label} the signal thread synced the log", f"stop forced by {why}" in err and "input log synced: true" in err,
          err.strip()[-200:])
    said, detail = trace_says(shell.trace, shell.pid, signals.SIGTERM, FORCED, main_only=False)
    if said is not None:
        check(f"{label} strace: the signal, then fdatasync, then exit_group({FORCED})", said, detail)
    pre = logged_rounds(path)
    # 起こし直す。切れたラウンドがあれば使わず、印の無いラウンドの出力をもう一度渡す。
    shell = Shell(binary, env={"UAR_LOG": path, "UAR_EFFECTS": "stdout"})
    rec = shell.until(lambda item: item["kind"] == RECOVERED, 10.0)
    check(f"{label} restarted: recovered", rec is not None, str(rec and {k: rec[k] for k in ("rounds", "unmarked")}))
    status, err, _ = shell.close()
    check(f"{label} restarted: ended with 0", status == 0, err.strip()[-200:])
    post = logged_rounds(path)
    check(f"{label} no logged input was lost", post[:len(pre)] == pre, f"{len(pre)} rounds before, {len(post)} after")
    ok, line = replays_clean(binary, path)
    check(f"{label} the whole log replays the same", ok, line)


def eof_case(binary, folder):
    """入力を閉じて普通に終わる時も、主スレッドがログを fdatasync してから終わる。"""
    label = "[exit on end of input]"
    path = os.path.join(folder, "uar-signal-eof.log")
    trace = os.path.join(folder, "uar-signal-eof.trace")
    if os.path.exists(path):
        os.remove(path)
    shell = Traced(binary, {"UAR_LOG": path}, trace)
    shell.send(inbound(0, msg(ECHO, 1)))
    shell.until(is_out(ECHOED), 2.0)
    status, err, _ = shell.close()
    check(f"{label} exit code 0 and the log synced", status == 0 and "synced (fdatasync) true" in err, err.strip()[-200:])
    said, detail = trace_says(shell.trace, shell.pid, None, 0)
    if said is not None:
        check(f"{label} strace: fdatasync on the main thread, then exit_group(0)", said, detail)


def stop_signals(binary, folder):
    print(f"note strace: {STRACE or 'not found; checked by the report on stderr only'}")
    for name, number in SIGNALS:
        stop_case(binary, folder, name, number, "idle")
        stop_case(binary, folder, name, number, "open", ASK if number != signals.SIGINT else ASK_ONCE)
        stop_case(binary, folder, name, number, "inside")
    stop_case(binary, folder, "TERM-once", signals.SIGTERM, "open", ASK_ONCE)
    forced_case(binary, folder, False)
    forced_case(binary, folder, True)
    eof_case(binary, folder)


def bgsync(binary, folder):
    """背後の同期: `UAR_SYNC_INTERVAL_MS` ごとに、主スレッドでないスレッドが fdatasync する。0 なら無い。"""
    if not STRACE:
        print("note strace not found; skipped")
        return
    for interval in (200, 1000, 0):
        label = f"[background sync {interval} ms]"
        path = os.path.join(folder, f"uar-bgsync-{interval}.log")
        trace = os.path.join(folder, f"uar-bgsync-{interval}.trace")
        if os.path.exists(path):
            os.remove(path)
        if os.path.exists(trace):
            os.remove(trace)
        full = dict(os.environ)
        full.update({"UAR_LOG": path, "UAR_SYNC_INTERVAL_MS": str(interval)})
        child = subprocess.Popen([STRACE, "-f", "-q", "-tt", "-o", trace, "-e", "trace=fdatasync", "--", binary],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, env=full)
        time.sleep(0.2)
        kids = open(f"/proc/{child.pid}/task/{child.pid}/children").read().split()
        pid = kids[0] if kids else "?"
        end = time.monotonic() + 4.2
        i = 0
        while time.monotonic() < end:
            child.stdin.write(frame(inbound(0, msg(ECHO, i))))
            i += 1
            time.sleep(0.02)
        child.stdin.write(frame(bytes([3])))
        child.stdin.close()
        child.stdout.read()
        child.wait(timeout=10)
        err = child.stderr.read().decode(errors="replace")
        stamps = []
        for line in open(trace).read().splitlines():
            parts = line.split()
            if len(parts) > 2 and parts[0] != pid and "fdatasync" in line and "resumed" not in line:
                h, m, sec = parts[1].split(":")
                stamps.append(int(h) * 3600 + int(m) * 60 + float(sec))
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        line = [x for x in err.splitlines() if "background syncs" in x]
        detail = (f"{len(stamps)} fdatasync from other threads in about 4.4 s, gaps "
                  f"{min(gaps) * 1000 if gaps else 0:.0f}..{max(gaps) * 1000 if gaps else 0:.0f} ms; {line[-1] if line else ''}")
        if interval == 0:
            check(f"{label} no fdatasync from another thread", not stamps, detail)
        else:
            want = 4.2 / (interval / 1000)
            check(f"{label} about one fdatasync per interval from another thread",
                  want * 0.7 <= len(stamps) <= want + 2 and all(abs(g - interval / 1000) < 0.05 + interval / 1000 * 0.2
                                                                for g in gaps), detail)


def main():
    binary, what = sys.argv[1], sys.argv[2]
    if what == "t20":
        t20(binary)
    elif what == "t21":
        t21(binary)
    elif what == "log":
        t22(binary, sys.argv[3] if len(sys.argv) > 3 else "/tmp")
    elif what == "pipe":
        pipe(binary, int(sys.argv[3]) if len(sys.argv) > 3 else 100000,
             sys.argv[4] if len(sys.argv) > 4 else None, sys.argv[5] if len(sys.argv) > 5 else "none",
             int(sys.argv[6]) if len(sys.argv) > 6 else None)
    elif what == "recovery-time":
        recovery_time(binary, sys.argv[3])
    elif what == "recover":
        recover(binary, sys.argv[3] if len(sys.argv) > 3 else "/tmp")
    elif what == "signals":
        stop_signals(binary, sys.argv[3] if len(sys.argv) > 3 else "/tmp")
    elif what == "bgsync":
        bgsync(binary, sys.argv[3] if len(sys.argv) > 3 else "/tmp")
    else:
        print(__doc__)
        sys.exit(2)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
