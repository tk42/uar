#!/usr/bin/env python3
"""Phase 0 の項目10: `uar_portd` を子プロセスとして駆動する。

核を駆動する別のプロセスである。枠付きの標準入出力で要求を送り、応答を確かめ、往復の時間を測る。

  drive.py BINARY [ROUNDS]

終了コードは、すべての確認が通れば 0。
"""
import os
import struct
import subprocess
import sys
import time

INJECT, TICK, DRAIN, ROUND = 1, 2, 3, 4
CAPACITY = 16


class Port:
    def __init__(self, binary):
        self.child = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.to_child = self.child.stdin.fileno()
        self.from_child = self.child.stdout.fileno()

    def send(self, data):
        os.write(self.to_child, data)

    def receive(self):
        data = b""
        while len(data) < 13:
            piece = os.read(self.from_child, 13 - len(data))
            if not piece:
                raise EOFError("the child closed its output")
            data += piece
        size, status, value = struct.unpack(">IBQ", data)
        assert size == 9, size
        return status, value

    def call(self, operation, value=0):
        self.send(struct.pack(">IBQ", 9, operation, value))
        return self.receive()

    def close(self):
        self.child.stdin.close()
        return self.child.wait(timeout=10)


def check(name, got, want):
    if got != want:
        print(f"FAIL {name}: got {got}, want {want}")
        sys.exit(1)
    print(f"ok   {name}: {got}")


def behaviour(binary):
    port = Port(binary)
    check("drain when empty", port.call(DRAIN), (1, 0))
    check("tick when idle", port.call(TICK), (1, 0))
    check("inject 5", port.call(INJECT, 5), (0, 0))
    check("inject 6", port.call(INJECT, 6), (0, 0))
    check("drain before a tick", port.call(DRAIN), (1, 0))
    check("tick", port.call(TICK), (0, 0))
    check("drain gives the oldest", port.call(DRAIN), (0, 5))
    check("tick", port.call(TICK), (0, 0))
    check("drain gives the next", port.call(DRAIN), (0, 6))
    accepted = [port.call(INJECT, 100 + i)[0] for i in range(CAPACITY + 1)]
    check("inject until full", accepted, [0] * CAPACITY + [1])
    moved = [port.call(TICK)[0] for _ in range(CAPACITY + 1)]
    check("tick until idle", moved, [0] * CAPACITY + [1])
    drained = [port.call(DRAIN) for _ in range(CAPACITY + 1)]
    check("drain in order", drained, [(0, 100 + i) for i in range(CAPACITY)] + [(1, 0)])
    check("round", port.call(ROUND, 2**64 - 1), (0, 2**64 - 1))
    check("unknown operation", port.call(9, 1), (255, 0))
    check("exit status at the end of the input", port.close(), 0)

    port = Port(binary)
    port.send(struct.pack(">I", 10) + b"\0" * 10)
    check("exit status for a frame of another length", port.close(), 2)

    port = Port(binary)
    port.send(struct.pack(">I", 9) + b"\0" * 3)
    check("exit status for a frame cut short", port.close(), 3)


def report(name, samples):
    samples.sort()
    count = len(samples)
    median = samples[count // 2] / 1000
    p99 = samples[count * 99 // 100] / 1000
    p999 = samples[count * 999 // 1000] / 1000
    print(
        f"{name}: n={count} median={median:.1f}us p99={p99:.1f}us p99.9={p999:.1f}us "
        f"max={samples[-1] / 1000:.1f}us mean={sum(samples) / count / 1000:.1f}us"
    )


def latency(binary, rounds):
    port = Port(binary)
    for i in range(1000):
        port.call(ROUND, i)

    one = []
    for i in range(rounds):
        start = time.perf_counter_ns()
        status, value = port.call(ROUND, i)
        one.append(time.perf_counter_ns() - start)
        if (status, value) != (0, i):
            print(f"FAIL round {i}: {(status, value)}")
            sys.exit(1)
    report("one frame (inject, tick, drain)", one)

    three = []
    for i in range(rounds):
        start = time.perf_counter_ns()
        a = port.call(INJECT, i)
        b = port.call(TICK)
        c = port.call(DRAIN)
        three.append(time.perf_counter_ns() - start)
        if (a, b, c) != ((0, 0), (0, 0), (0, i)):
            print(f"FAIL three frames {i}: {(a, b, c)}")
            sys.exit(1)
    report("three frames (inject; tick; drain)", three)
    check("exit status after the measurement", port.close(), 0)


if __name__ == "__main__":
    binary = sys.argv[1]
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 100000
    behaviour(binary)
    latency(binary, rounds)
