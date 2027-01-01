#!/usr/bin/env python3
"""殻(`uar_shell`)を子プロセスとして駆動する試験と測定(docs/phase5a.md §6、§7)。

  drive.py BINARY t20           期限(T-20): 実時計で、指定した時刻より前に届かない。終わった世代の期限は届かない
  drive.py BINARY t21           効果の往復(T-21): 再起動の前の世代への結果は、新しい世代に届かず、破棄が記録される
  drive.py BINARY log DIR       入力ログと再生(T-22): 記録した実行を再生し、出力が同じかを確かめる
  drive.py BINARY pipe [N]      標準入出力の往復: Echo を送り、その出力を読むまでの時間を N 回測る

枠は「4バイトの長さ(ビッグエンディアン)と本体」である。本体の形は docs/phase5a.md §4 にある。
終了コードは、すべての確認が通れば 0。
"""
import os
import struct
import subprocess
import sys
import time

KEEP, LATEST, DISCARD = 0, 1, 2
ARM, FIRED, ASK, ANSWER, ECHO, CRASH = 1, 2, 3, 4, 5, 6
TIMER, RANG, EFFECT, GOT, ECHOED = 1, 2, 3, 4, 5
OUT, EVENT, DISCARDED = 0x81, 0x82, 0x83
RESTARTED, STEP_ENDED = 4, 8
UNIT = 0.001  # 論理時刻の1単位は 1 ミリ秒


def msg(kind, a=0, b=0):
    return struct.pack(">BQQ", kind, a, b)


def inbound(worker, m, policy=KEEP, key=0):
    return struct.pack(">BBQQ", 1, policy, key, worker) + m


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
        os.write(self.to_child, frame(body))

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


def pipe(binary, rounds):
    """殻の標準入出力の往復: Echo を1つ送り、その出力を読み終えるまで。"""
    shell = Shell(binary)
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
    print(f"shell pipe round trip (one Echo in, its output out): n={n} median={at(500):.2f}us "
          f"p99={at(990):.2f}us p99.9={at(999):.2f}us max={samples[-1] / 1000:.2f}us "
          f"mean={sum(samples) / n / 1000:.2f}us")
    check("exit status 0", status == 0, f"{status} {err.strip()}")


def main():
    binary, what = sys.argv[1], sys.argv[2]
    if what == "t20":
        t20(binary)
    elif what == "t21":
        t21(binary)
    elif what == "log":
        t22(binary, sys.argv[3] if len(sys.argv) > 3 else "/tmp")
    elif what == "pipe":
        pipe(binary, int(sys.argv[3]) if len(sys.argv) > 3 else 100000)
    else:
        print(__doc__)
        sys.exit(2)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
