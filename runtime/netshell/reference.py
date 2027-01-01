#!/usr/bin/env python3
"""設計書 §12.2.1 のサンプルの判断の参照実装(docs/phase5a.md §12)。

  reference.py LOG

殻(`uar_netshell`)の入力ログ LOG のラウンドの入力だけを読み、見張り役と判断役の判断(指示、完了、
取り消し、破棄)を、Kernel もアダプタも使わずに、次の規則から求める。そして、ログに書かれた出力
(殻が実際に出したもの)と比べる。一致すれば 0 で終わる。

- 論理時刻は、ラウンドの幅の和である。
- 読みはキーごとに、ラウンドの中の最後のものだけが見張り役に届く(置換の方針。見張り役の Mailbox は
  毎ラウンド空になるので、待つものは無い)。見張り役は、キーの最後の出現の順に動く。
- 見張り役は、値がしきい値(100)に下から届いたら知らせる。しきい値より下なら、下に戻る。
- 判断役は、1つのラウンドで、期限(指示の順)、結果、外からの入力(失敗)、知らせの順に受ける。
  知らせごとに、通し番号を付けた指示を出し、その時刻の 200 後の期限を持つ。結果が先なら完了、期限が
  先なら取り消し。後から来たほうは無視する。
- 判断役が失敗すると、次の世代は通し番号 0 から始まる。前の世代への結果は破棄され、前の世代の期限は
  忘れられる。失敗と読みが同じラウンドにあるときは、判断の順が Kernel の順番に依るので、そのラウンド
  を「曖昧」として報告する(試験はそうならないように入力を与える)。

Kernel の順番(round robin)や Mailbox の満杯は扱わない。殻の試験の入力がそれに触れないことを前提に
した、独立の実装である。
"""
import struct
import sys

THRESHOLD = 100
TIMEOUT = 200
CONTROLLER = 4
START, RETRY, UP, LOST, READING, ALERT, RESULT, TIMEOUT_MSG, CRASH = range(1, 10)
O_COMMAND, O_DONE, O_CANCEL = 4, 6, 7


def frames(data):
    i = 0
    while i < len(data):
        (n,) = struct.unpack(">I", data[i:i + 4])
        yield data[i + 4:i + 4 + n]
        i += 4 + n


def msg(b):
    return struct.unpack(">BQQQ", b)


def read_log(path):
    it = frames(open(path, "rb").read())
    rounds = []
    for head in it:
        assert head[0] == 0x52, head[:1]
        dt, nr, ni = struct.unpack(">QQQ", head[1:25])
        replies = []
        for _ in range(nr):
            b = next(it)
            _, w, g = struct.unpack(">BQQ", b[:17])
            replies.append((w, g, msg(b[17:42])))
        inbound = []
        for _ in range(ni):
            b = next(it)
            _, policy, key, w = struct.unpack(">BBQQ", b[:18])
            inbound.append((policy, key, w, msg(b[18:43])))
        outs = next(it)
        assert outs[0] == 0x4F
        ns, nd, ne = struct.unpack(">QQQ", outs[1:25])
        sent = [struct.unpack(">B5Q", next(it)[1:42]) for _ in range(ns)]
        discarded = []
        for _ in range(nd):
            b = next(it)[1:]
            _, w, g = struct.unpack(">BQQ", b[:17])
            discarded.append((w, g, msg(b[17:42])))
        for _ in range(ne):
            next(it)
        assert next(it)[0] == 0x45
        rounds.append({"dt": dt, "replies": replies, "inbound": inbound, "sent": sent, "discarded": discarded})
    return rounds


def decide(rounds):
    now = 0
    gen, seq = 0, 0
    pending = {}
    timers = []
    high = {0: False, 1: False}
    said, discarded, ambiguous = [], [], []
    for n, r in enumerate(rounds):
        now += r["dt"]
        timers = [t for t in timers if t[0] == gen]
        due = [t for t in timers if t[2] <= now]
        timers = [t for t in timers if t[2] > now]
        results = []
        for w, g, m in r["replies"]:
            if w != CONTROLLER or m[0] != RESULT:
                continue
            if g == gen:
                results.append(m)
            else:
                discarded.append((w, g, m))
        crash = any(w == CONTROLLER and m[0] == CRASH for _, _, w, m in r["inbound"])
        last = {}
        order = []
        for _, key, w, m in r["inbound"]:
            if m[0] == READING:
                if key in last:
                    order.remove(key)
                order.append(key)
                last[key] = m[2]
        for g, s, _ in due:
            if s in pending:
                del pending[s]
                said.append(("cancel", g, s))
        for m in results:
            s, v = m[1], m[2]
            if s in pending:
                del pending[s]
                said.append(("done", gen, s, v))
        if crash:
            if order:
                ambiguous.append(n)
            gen, seq, pending, timers = gen + 1, 0, {}, []
        for key in order:
            v = last[key]
            if v < THRESHOLD:
                high[key] = False
            elif not high[key]:
                high[key] = True
                said.append(("command", gen, seq, key, v))
                pending[seq] = key
                timers.append((gen, seq, now + TIMEOUT))
                seq += 1
    return said, discarded, ambiguous


def recorded(rounds):
    said, discarded = [], []
    for r in rounds:
        for k, w, g, a, b, c in r["sent"]:
            if w != CONTROLLER:
                continue
            if k == O_COMMAND:
                said.append(("command", g, a, b, c))
            elif k == O_DONE:
                said.append(("done", g, a, b))
            elif k == O_CANCEL:
                said.append(("cancel", g, a))
        discarded.extend(d for d in r["discarded"] if d[0] == CONTROLLER)
    return said, discarded


def main():
    rounds = read_log(sys.argv[1])
    want, want_discarded, ambiguous = decide(rounds)
    got, got_discarded = recorded(rounds)
    print(f"reference: rounds={len(rounds)} decisions={len(want)} discarded={len(want_discarded)} ambiguous={ambiguous}")
    for item in want:
        print("  ", item)
    ok = want == got and want_discarded == got_discarded and not ambiguous
    if not ok:
        print("MISMATCH")
        print("  recorded:", got)
        print("  recorded discarded:", got_discarded)
        print("  reference discarded:", want_discarded)
    print("reference: " + ("the decisions are the same" if ok else "the decisions differ"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
