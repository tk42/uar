#!/usr/bin/env python3
"""ポート形態(`uar_portform`)を子プロセスとして駆動する試験と測定(docs/phase5a.md §4、§7)。

  drive.py BINARY t24        T-24: T-11 の呼び出し列を枠で送り、観測イベントの列がリンク形態と同じかを確かめる
  drive.py BINARY bench [N]  往復の時間: inject、tick、drain の3枠の1周期と、drain の1枠を、それぞれ N 回測る

終了コードは、すべての確認が通れば 0。
"""
import os
import struct
import subprocess
import sys
import time

OPEN, TICK, ADVANCE, INJECT, DRAIN, SHUTDOWN, LINK = 0x10, 1, 2, 3, 4, 5, 0x11
PASSER, ECHO = 0, 1
PROGRESS, IDLE, INJECTED, DRAINED = 1, 2, 6, 7
BEGAN, ENDED = 7, 8


class Port:
    def __init__(self, binary):
        self.child = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.to_child = self.child.stdin.fileno()
        self.from_child = self.child.stdout.fileno()

    def read_exact(self, n):
        data = b""
        while len(data) < n:
            piece = os.read(self.from_child, n - len(data))
            if not piece:
                raise EOFError("the port closed its output")
            data += piece
        return data

    def call(self, body):
        os.write(self.to_child, struct.pack(">I", len(body)) + body)
        (size,) = struct.unpack(">I", self.read_exact(4))
        return parse(self.read_exact(size))

    def close(self):
        self.child.stdin.close()
        return self.child.wait(timeout=10)


def parse(body):
    first = body[0]
    tag, a, b = struct.unpack(">BQQ", body[1:18])
    at = 18
    outs = []
    if tag == DRAINED:
        outs = list(struct.unpack(f">{a}Q", body[at:at + 8 * a]))
        at += 8 * a
    (n,) = struct.unpack(">Q", body[at:at + 8])
    at += 8
    events = [struct.unpack(">B8Q", body[at + 65 * i:at + 65 * (i + 1)]) for i in range(n)]
    assert at + 65 * n == len(body), (len(body), at, n)
    return {"first": first, "answer": (tag, a, b), "outs": outs, "events": events}


def began(w, g, kind, s=0):
    return (BEGAN, w, g, kind, s, 0, 0, 0, 0)


def ended(w, g, how):
    return (ENDED, w, g, how, 0, 0, 0, 0, 0)


INIT, MSG = 0, 1
INIT_OK, NEXT = 0, 2

# refine/ の Scenarios.antt の `t01-log`(T-11 の観測イベントの列)を、この符号化で書いたもの。
T01_LOG = [
    began(0, 0, INIT), ended(0, 0, INIT_OK), began(1, 0, INIT), ended(1, 0, INIT_OK),
    began(0, 0, MSG, 0), ended(0, 0, NEXT), began(1, 0, MSG, 1), ended(1, 0, NEXT),
    began(0, 0, MSG, 2), ended(0, 0, NEXT), began(1, 0, MSG, 3), ended(1, 0, NEXT),
]
# 同じく `t01-told`(ホストへの答えの列): 受理、進んだ tick が6回、Idle。
T01_TOLD = [(INJECTED, 0, 0)] + [(PROGRESS, 0, 0)] * 6 + [(IDLE, 0, 0)]

failures = 0


def check(name, ok, detail=""):
    global failures
    print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""))
    if not ok:
        failures += 1


def inject(r, w, m):
    return struct.pack(">BQQQ", INJECT, r, w, m)


def t24(binary):
    port = Port(binary)
    opened = port.call(bytes([OPEN, 0]))
    check("open", opened["first"] == OPEN and opened["events"] == [])
    answers, events = [], []
    for body in [inject(0, 0, 3)] + [bytes([TICK, PASSER])] * 7:
        reply = port.call(body)
        answers.append(reply["answer"])
        events.extend(reply["events"])
    link = port.call(bytes([LINK]))["events"]
    check("the port form's observations equal the link form's", events == link, f"{len(events)} and {len(link)} events")
    check("the link form's observations are refine's t01-log", link == T01_LOG)
    check("the port form's answers are refine's t01-told", answers == T01_TOLD, str(answers))
    # 同じ実行ファイルを別のプロセスとしてもう一度起こし、同じ列を送る(T-11 の再生)。
    again = Port(binary)
    again.call(bytes([OPEN, 0]))
    events_again = []
    for body in [inject(0, 0, 3)] + [bytes([TICK, PASSER])] * 7:
        events_again.extend(again.call(body)["events"])
    check("a second process gives the same observations", events_again == events)
    check("exit status 0 when the input closes", port.close() == 0 and again.close() == 0)
    # 枠の誤り
    for name, data, want in [
        ("a frame of length 0", struct.pack(">I", 0), 2),
        ("a frame longer than 64", struct.pack(">I", 65) + bytes(65), 2),
        ("a body that ends early", struct.pack(">I", 9) + bytes([OPEN]), 3),
        ("an unknown request", struct.pack(">I", 2) + bytes([OPEN, 0]) + struct.pack(">I", 1) + bytes([99]), 5),
    ]:
        child = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        child.communicate(data, timeout=10)
        check(f"exit status for {name}", child.returncode == want, str(child.returncode))


def report(name, samples):
    samples.sort()
    n = len(samples)
    at = lambda q: samples[min(n - 1, n * q // 1000)] / 1000
    print(f"{name}: n={n} median={at(500):.2f}us p99={at(990):.2f}us p99.9={at(999):.2f}us "
          f"max={samples[-1] / 1000:.2f}us mean={sum(samples) / n / 1000:.2f}us")


def bench(binary, rounds):
    port = Port(binary)
    port.call(bytes([OPEN, 1]))
    while port.call(bytes([TICK, ECHO]))["answer"][0] == PROGRESS:  # 2つのワーカーの init
        pass
    warm_up = 1000
    cycle, single = [], []
    for i in range(warm_up + rounds):
        start = time.perf_counter_ns()
        a = port.call(inject(0, 0, i))
        t = port.call(bytes([TICK, ECHO]))
        d = port.call(bytes([DRAIN]))
        middle = time.perf_counter_ns()
        e = port.call(bytes([DRAIN]))
        done = time.perf_counter_ns()
        if a["answer"][0] != INJECTED or t["answer"][0] != PROGRESS or d["outs"] != [i] or e["outs"] != []:
            print("FAIL unexpected reply", a, t, d, e)
            sys.exit(1)
        if i >= warm_up:
            cycle.append(middle - start)
            single.append(done - middle)
    report("port cycle (inject, tick, drain: 3 frames each way)", cycle)
    report("port round trip (one drain frame each way)", single)
    check("exit status 0", port.close() == 0)


def main():
    binary, what = sys.argv[1], sys.argv[2]
    if what == "t24":
        t24(binary)
    elif what == "bench":
        bench(binary, int(sys.argv[3]) if len(sys.argv) > 3 else 100000)
    else:
        print(__doc__)
        sys.exit(2)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
