#!/usr/bin/env python3
"""殻(`uar_netshell`)が起動する子プロセスの例: 指示を受けて結果を返す(docs/phase5a.md §11)。

標準入力から枠(4バイトの長さと本体)を読む。本体は殻の出力の符号化(41バイト: 種類、位置、世代、
3つの数)で、指示(種類 4: 位置、世代、通し番号、キー、値)と取り消し(種類 7: 位置、世代、通し番号)
である。指示には、結果の枠(32バイト: 位置、世代、通し番号、値 + 1)を標準出力に返す。

- 値が 999 なら、返さずにコード 3 で終わる(子プロセスの終わりの試験)。
- 値が 500 以上なら、返さない(期限が先に来る試験)。
- 値が 300 以上なら、150 ミリ秒の後に返す(判断役が再起動した後に結果が来る試験)。
- ほかは、すぐに返す。

`ACTUATOR_LOG` があれば、受けたものと自分のプロセス番号を、そのファイルに1行ずつ足す。標準入力が
閉じれば 0 で終わる。
"""
import os
import struct
import sys
import threading
import time

log_path = os.environ.get("ACTUATOR_LOG")
lock = threading.Lock()


def note(text):
    if log_path:
        with open(log_path, "a") as f:
            f.write(f"{os.getpid()} {text}\n")


def read_exact(n):
    data = b""
    while len(data) < n:
        piece = os.read(0, n - len(data))
        if not piece:
            return None
        data += piece
    return data


def reply(w, g, s, v):
    body = struct.pack(">QQQQ", w, g, s, v)
    with lock:
        os.write(1, struct.pack(">I", len(body)) + body)


def main():
    note("started")
    while True:
        head = read_exact(4)
        if head is None:
            note("input closed")
            return 0
        (size,) = struct.unpack(">I", head)
        body = read_exact(size)
        if body is None or len(body) != 41:
            note("bad frame")
            return 2
        kind, w, g, a, b, c = struct.unpack(">BQQQQQ", body)
        if kind == 4:
            note(f"command {w} {g} {a} {b} {c}")
            if c == 999:
                note("exiting with 3")
                return 3
            if c >= 500:
                continue
            if c >= 300:
                threading.Timer(0.15, reply, (w, g, a, c + 1)).start()
            else:
                reply(w, g, a, c + 1)
        elif kind == 7:
            note(f"cancel {w} {g} {a}")


if __name__ == "__main__":
    sys.exit(main())
