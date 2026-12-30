# UAR Core Semantics

**Version:** 0.1.0-draft
**作成日:** 2026-12-31
**状態:** 草案・レビュー待ち
**対応する設計書:** `docs/design.md` v0.3.0-draft
**検証:** 未実施。AnTT のモデルも Rattle の実装もまだ存在しない。

---

## 0. 位置づけ

本書は UAR の参照意味論を定める。AnTT の抽象モデルと Rattle の実装は、どちらも本書を仕様とする。設計書と本書が食い違う場合、意味論については本書を正とし、設計書を直す。

意味論は、状態 Σ と、決定的な遷移関数

    step : Σ × Input → Σ × Output

で与える。アプリケーションのコードはモデルに含めない。アクターが step の中で行う操作と、step が返す結果は、モデルにとって入力である。

本書の手続きは擬似コードで書く。`:=` は状態の更新、`obs(...)` は観測イベントの追加を表す。

## 1. 静的パラメータ

Runtime の生成時に決まり、以後変わらないものである。

### 1.1 監視ツリー

    Node   = Worker ⊎ Sup              節点の有限集合
    root   : Sup                       根
    parent : Node \ {root} → Sup       親
    children : Sup → list Node         子の宣言順の列

`parent` は木をなす。`subtree(s)` は s 自身を除く s の子孫の集合とする。

**宣言順。** ワーカーを、ツリーの深さ優先・行きがけ順に並べた全順序を宣言順と呼ぶ。「起動順」は宣言順、「起動の逆順」はその逆である。ワーカーの総数を n とする。

ワーカー w は次を持つ。

    restart(w) ∈ {Permanent, Transient, Temporary}
    cap(w)     ∈ ℕ, cap(w) ≥ 1         Mailbox の容量
    watches(w) : list Worker           重複なし、w 自身を含まない

Supervisor s は次を持つ。

    restart(s) ∈ {Permanent, Transient, Temporary}     (root を除く)
    R(s) ∈ ℕ                                           再起動の上限回数
    W(s) ∈ ℕ, W(s) ≥ 1                                 時間窓

`watchers(w)` は、w を watches に含むワーカーを宣言順に並べた列とする。

### 1.2 型と述語

    Msg, Out, St, Code                 メッセージ、出力、アクターの状態、失敗コード
    Accepts : Worker × Msg → Prop      子 w がメッセージ m を受け付ける

`Accepts` は P-04 のための述語である。型付きファサードを使う場合、「m は w の射影に成功する」として与える。使わない場合は恒真とする。

### 1.3 Config と上限

    rid    : RuntimeId                 ホストが与える runtime 識別子
    K_out  ∈ ℕ                         Outbox の容量
    GEN_MAX, SEQ_MAX, TIME_MAX ∈ ℕ     カウンタの上限

カウンタの上限はモデルのパラメータとする。実装では整数型の最大値になる。モデルと試験では小さな値を与えて、枯渇を直接起こせるようにする。

### 1.4 識別子とアドレス

    Gen  = {0, …, GEN_MAX}
    Seq  = {0, …, SEQ_MAX}
    Time = {0, …, TIME_MAX}

    Addr = (rid : RuntimeId, w : Worker)
    Pid  = (rid : RuntimeId, w : Worker, g : Gen)
    Dest = ToAddr(Addr) | ToPid(Pid)

### 1.5 終了理由と分類

    Reason = Normal | Failed(Code) | Shutdown | RestartLimit | ResourceExceeded
    Class  = normal | abnormal | planned

    classify(Normal)           = normal
    classify(Failed(_))        = abnormal
    classify(Shutdown)         = planned
    classify(RestartLimit)     = abnormal
    classify(ResourceExceeded) = abnormal

    wants(Permanent, c) = (c ≠ planned)
    wants(Transient, c) = (c = abnormal)
    wants(Temporary, c) = false

v0.1 の遷移は ResourceExceeded を発生させない。

## 2. 状態

    Σ = {
      phase   : Active | Stopping(StopReason) | Stopped(StopReason)
      now     : Time
      seq     : Seq                    次に割り当てる通し番号
      worker  : Worker → WState
      sup     : Sup → SState
      queue   : list Worker            実行キュー
      running : Option Worker
      outbox  : list Out
    }

    StopReason = HostShutdown | RootRestartLimit | CounterExhausted

    WState = {
      gen   : Gen                      現在世代、または最後の世代の番号
      life  : NoGen | Live(stage, mailbox, slots)
    }
    stage   = Created | Initializing | Ready(St) | Running
    mailbox : list (Seq × Msg)
    slots   : watches(w) → Slot
    Slot    = Empty | Pending(Seq, Gen, Reason)

    SState = {
      up      : Bool                   稼働期間の中にあるか
      history : list Time              再起動試行の時刻
    }

設計書 §4.2 の状態との対応は次のとおり。

| 設計書 | 本書 |
| --- | --- |
| Created | Live, stage = Created |
| Idle | Live, stage = Ready, 保留イベントなし |
| Runnable | Live, stage = Ready, 保留イベントあり |
| Running | Live, stage = Initializing または Running |
| Terminated | その世代はもはや現在世代でない |

### 2.1 導出定義

    Live(w)            ⇔ worker(w).life = Live(…)
    valid(Pid(r,w,g))  ⇔ r = rid ∧ Live(w) ∧ worker(w).gen = g
    pending(w)         = mailbox の要素 ∪ Pending である slot
    nextEvent(w)       = pending(w) のうち通し番号が最小のもの
    lastTerminated(w)  = worker(w).gen        (¬Live(w) のとき)
                       = worker(w).gen − 1    (Live(w) かつ gen ≥ 1 のとき。gen = 0 なら未定義)
    exhausted_seq      ⇔ seq = SEQ_MAX

通し番号は割当てのたびに 1 増える。`seq = SEQ_MAX` のとき、割り当てられる番号は残っていない。

### 2.2 初期状態

`Runtime::new(config, tree)` は宣言を検査する。次のいずれかに反すれば InitError を返し、Runtime を作らない。

- ChildId が一意である。
- watches の対象がワーカーであり、自分自身でなく、重複しない。
- `cap(w) ≥ 1`、`W(s) ≥ 1`。
- 節点数、Mailbox 容量の総和、watch のペア数が Config の上限以内である。

検査に通れば、初期状態 σ₀ は次のとおり。

    phase = Active, now = 0, seq = 0, running = None, outbox = []
    すべての w : gen = 0, life = Live(Created, [], すべて Empty)
    すべての s : up = true, history = []
    queue = 宣言順に並べた全ワーカー

Runtime の生成ではアプリケーションのコードを実行しない。

## 3. 入力と出力

### 3.1 入力

    Input =
      | TickBegin
      | CtxSend(dest : Dest, m : Msg)      事前条件: Accepts(dest.w, m)
      | CtxEmit(o : Out)
      | TickEnd(r : StepResult)
      | Advance(dt : ℕ)
      | Inject(a : Addr, m : Msg)          事前条件: Accepts(a.w, m)
      | Drain
      | Shutdown

    StepResult = InitOk(St) | InitErr(Code) | Next(St) | Stop | Fail(Code)

`Accepts` を満たさない送信は、入力として存在しない。モデルでは入力の型に証明を持たせ、実装では送信の事前条件とする。

### 3.2 整形式な入力列

ホスト操作は、入力の列に次のように対応する。

| ホスト操作 | 入力の列 |
| --- | --- |
| `tick()` | TickBegin。出力が StartInit なら続けて TickEnd(InitOk または InitErr)。StartStep なら CtxSend と CtxEmit を0回以上、続けて TickEnd(Next、Stop、Fail のいずれか) |
| `advance(dt)` | Advance(dt) |
| `inject(a, m)` | Inject(a, m) |
| `drain()` | Drain |
| `shutdown()` | Shutdown |

この形に従う列を整形式と呼ぶ。整形式でない入力(たとえば `running = None` のときの CtxSend)に対して、`step` は状態を変えずに Invalid を返す。不変条件は Invalid でも保たれる。以下、整形式な入力だけを扱う。

### 3.3 出力

    Output =
      | StartInit(w, pid) | StartStep(w, St, Event) | Idle | Halted(StopReason)
      | SendResult | EmitResult
      | Ended | Ok | Drained(list Out)
      | Invalid

    Event      = Message(Msg) | Down(target : Worker, g : Gen, reason : Reason)
    SendResult = Accepted | Full(Msg) | NotRunning(Msg) | Gone(Msg)
               | WrongRuntime(Msg) | Stopped(Msg)
    EmitResult = Accepted | Full(Out)

各遷移は、出力に加えて観測イベントの列を返す。

    Obs =
      | StepBegan(w, g, kind)          kind = Init | Msg(seq) | Down(seq, target, tg)
      | StepEnded(w, g, StepOutcome)   StepOutcome は StepResult から状態を除いたもの
      | Exited(w, g, Reason)
      | Restarted(w, g)
      | NotRestarted(Node)
      | Escalated(Sup)
      | SupRestarted(Sup)
      | RuntimeStopped(StopReason)

ホスト操作の結果は、対応する入力列の出力と観測イベントを連結したものである。`tick` の結果は次で定める。

- 呼び出しの終了時に `phase = Stopped(r)` なら Stopped(r)。
- そうでなく、step を実行したなら Progress。
- そうでなければ Idle。

## 4. 補助手続き

以下の手続きは Σ を更新する。手続きが停止(§4.7 の `halt`)に移行した場合、呼び出し元は残りの処理を行わずに戻る。

### 4.1 enqueue

    enqueue(w):
      w が queue に無ければ、queue の末尾に加える

### 4.2 deliver(送信の共通部分)

    deliver(dest, m) → SendResult:
      1. dest.rid ≠ rid                          → WrongRuntime(m)
      2. phase ≠ Active                          → Stopped(m)
      3. dest = ToAddr(_, w) かつ ¬Live(w)       → NotRunning(m)
         dest = ToPid(p) かつ ¬valid(p)          → Gone(m)
      4. |mailbox(w)| = cap(w)                   → Full(m)
      5. exhausted_seq                           → phase := Stopping(CounterExhausted)
                                                   Stopped(m)
      6. mailbox(w) := mailbox(w) ++ [(seq, m)]
         seq := seq + 1
         stage(w) = Ready なら enqueue(w)
         Accepted

検査の順序は上のとおりとする。満杯の検査を枯渇の検査より先に行うので、受理されない送信が停止を引き起こすことはない。

失敗した送信は状態を変えない。ただし手順5は phase を変える。

実装は、アドレスの ChildId が範囲外の場合も WrongRuntime を返す。runtime 識別子の一意性というホストの契約が破られても、メモリ安全性を保つためである。

### 4.3 endGeneration

    endGeneration(w, reason):                    事前条件: Live(w)
      g := worker(w).gen
      w の状態、mailbox を破棄する
      worker(w).life := NoGen                    slots もここで失われる
      queue から w を除く
      obs(Exited(w, g, reason))

### 4.4 notify(集約型 watch の更新)

    notify(x, g, reason):
      v ∈ watchers(x) を宣言順に、Live(v) であるものについて:
        slot(v, x) = Empty のとき:
          exhausted_seq なら halt(CounterExhausted)
          slot(v, x) := Pending(seq, g, reason)
          seq := seq + 1
          stage(v) = Ready なら enqueue(v)
        slot(v, x) = Pending(s, _, _) のとき:
          slot(v, x) := Pending(s, g, reason)    通し番号は変えない

### 4.5 startWorker と startSubtree

    startWorker(x):                              事前条件: ¬Live(x)
      worker(x).gen = GEN_MAX なら halt(CounterExhausted)
      worker(x).gen := worker(x).gen + 1
      worker(x).life := Live(Created, [], すべて Empty)
      enqueue(x)
      obs(Restarted(x, worker(x).gen))

    startSubtree(s):                             事前条件: subtree(s) に Live なワーカーがない
      s と subtree(s) のすべての Supervisor について up := true
      obs(SupRestarted(s))
      subtree(s) のワーカー x を宣言順に: startWorker(x)

### 4.6 decide と escalate

    decide(s, c, reason):                        c は s の子。s の方針関数の適用
      ¬wants(restart(c), classify(reason)) なら:
        obs(NotRestarted(c)); 戻る
      live := [t ∈ history(s) | now − t < W(s)]
      |live| ≥ R(s) なら:
        escalate(s); 戻る
      history(s) := live ++ [now]
      c がワーカーなら startWorker(c)、Supervisor なら startSubtree(c)

    escalate(s):
      obs(Escalated(s))
      K := subtree(s) の Live なワーカーを、宣言順の逆に並べた列
      K の各 x について: g_x := worker(x).gen; endGeneration(x, Shutdown)
      K の各 x について(同じ順): notify(x, g_x, Shutdown)
      s と subtree(s) のすべての Supervisor について: up := false; history := []
      s = root なら halt(RootRestartLimit); 戻る
      decide(parent(s), s, RestartLimit)

`history` は、窓の外に出た試行を捨てながら更新する。論理時刻は減らないので、捨てた試行が後で数えられることはない。`|live| < R(s)` のときだけ追加するので、長さは R(s) を超えない。

`escalate` は部分木のワーカーをすべて終了させてから notify する。このため、部分木の中の監視者には通知が記録されず、通し番号も消費しない。記録しても直後に監視者自身が終了して失われるので、観測できる結果は変わらない。

`decide` と `escalate` の相互再帰は、s が根に向かって進むので、ツリーの深さ以内で止まる。1回の遷移で実行される再起動(startWorker または startSubtree)は高々1回である。

方針関数そのものは、`(restart(c), classify(reason), history(s), now)` から Stop、Restart、Escalate のいずれかを返す純粋関数である。`decide` はその結果を実行する。

### 4.7 terminate と halt

    terminate(w, reason):                        ワーカーの世代の終了処理。phase = Active
      g := worker(w).gen
      endGeneration(w, reason)
      notify(w, g, reason)
      decide(parent(w), w, reason)

    halt(r):                                     事前条件: running = None
      Live なワーカー x を宣言順の逆に: endGeneration(x, Shutdown)
      queue := []
      phase := Stopped(r)
      obs(RuntimeStopped(r))

`halt` は notify も decide も呼ばない。新しい通し番号も世代番号も必要としない。

## 5. 遷移

### 5.1 TickBegin

    事前条件: running = None
      phase = Stopped(r)      → 出力 Halted(r)。状態は不変
      queue = []              → 出力 Idle。状態は不変
      それ以外:
        w := pick(σ)          queue の要素。Round Robin では先頭
        queue から w を除く
        g := worker(w).gen
        stage(w) = Created のとき:
          stage(w) := Initializing; running := Some(w)
          obs(StepBegan(w, g, Init))
          出力 StartInit(w, Pid(rid, w, g))
        stage(w) = Ready(st) のとき:
          e := nextEvent(w)                      不変条件 I-6 により存在する
          e がメッセージ (s, m) なら mailbox(w) の先頭を除く
          e が slot(w, x) = Pending(s, tg, r) なら slot(w, x) := Empty
          stage(w) := Running; running := Some(w)
          obs(StepBegan(w, g, …))
          出力 StartStep(w, st, e に対応する Event)

`pick` は遷移関数の引数である。安全性の性質は、queue の要素を返す任意の `pick` について成り立つ。

### 5.2 CtxSend と CtxEmit

    CtxSend(dest, m):      事前条件: running = Some(w), stage(w) = Running
      出力 deliver(dest, m)

    CtxEmit(o):            事前条件: running = Some(w), stage(w) = Running
      |outbox| = K_out     → 出力 Full(o)
      それ以外              → outbox := outbox ++ [o]; 出力 Accepted

init の実行中(stage = Initializing)は、どちらも Invalid である。

CtxEmit は phase に依存しない。Stopping の間も、容量があれば出力を受理する。Outbox は通し番号を使わず、Runtime の停止後も取り出せるためである。

自分宛ての送信は、stage が Running なので enqueue されない。TickEnd で扱う。

### 5.3 TickEnd

    TickEnd(r):            事前条件: running = Some(w)
      g := worker(w).gen
      running := None
      obs(StepEnded(w, g, r から状態を除いたもの))

      phase = Active のとき:
        r = InitOk(st) または Next(st):
          stage(w) := Ready(st)
          pending(w) ≠ ∅ なら enqueue(w)
        r = InitErr(c):  terminate(w, Failed(c))
        r = Stop:        terminate(w, Normal)
        r = Fail(c):     terminate(w, Failed(c))

      phase = Stopping(sr) のとき:
        r = Next(st):    stage(w) := Ready(st)
        r = Stop:        endGeneration(w, Normal)
        r = Fail(c):     endGeneration(w, Failed(c))
        halt(sr)

      出力 Ended

Stopping のとき、step の結果は事実のとおりに記録する。Stop や Fail を返した世代は、その理由で終了する。ただし notify も decide も行わない。Next を返した世代は、直後の `halt` で Shutdown として終了する。

Stopping は CtxSend の中でしか始まらないので、init の実行中に Stopping になることはない。遷移関数を全域にするため、モデルでは Stopping のときの InitOk を Next と、InitErr を Fail と同じに扱う。

出力 `Halted(r)` は、遷移の終了時に `phase = Stopped(r)` であることを表す。すでに停止していた場合と、その遷移で停止した場合の両方で使う。

### 5.4 Advance

    事前条件: running = None
      phase = Stopped(r)       → 出力 Halted(r)。状態は不変
      dt > TIME_MAX − now      → halt(CounterExhausted); 出力 Halted(CounterExhausted)
      それ以外                  → now := now + dt; 出力 Ok

`dt = 0` は何もしない。

### 5.5 Inject

    事前条件: running = None
      res := deliver(ToAddr(a), m)
      phase = Stopping(sr) なら halt(sr)         deliver が枯渇を検知した場合
      出力 res

### 5.6 Drain

    事前条件: running = None
      出力 Drained(outbox); outbox := []

Drain は phase に依存しない。

### 5.7 Shutdown

    事前条件: running = None
      phase = Stopped(r)       → 出力 Halted(r)。状態は不変
      それ以外                  → halt(HostShutdown); 出力 Ok

停止理由は最初のものを保つ。

## 6. カウンタ枯渇

枯渇を検知する箇所と、そのときの結果をまとめる。

| カウンタ | 検知する箇所 | 結果 |
| --- | --- | --- |
| 通し番号 | CtxSend の中の deliver | 送信は Stopped(m)。phase は Stopping。TickEnd で halt |
| 通し番号 | Inject の中の deliver | 送信は Stopped(m)。同じ遷移の中で halt |
| 通し番号 | notify(slot が Empty から Pending になる時) | 終了処理の残りを打ち切り、halt |
| 世代番号 | startWorker | 再起動の残りを打ち切り、halt |
| 論理時刻 | Advance | halt |

Stopping が現れるのは、CtxSend が枯渇を検知してから、その step の TickEnd までの間だけである。他の箇所では、検知と同じ遷移の中で Stopped まで進む。どの場合も、`halt` が実行される時点で Running の世代は存在しない。

`halt` に至るまでに一部だけ進んだ処理(一部の slot の更新、一部のワーカーの再起動)は、`halt` がすべての世代を終了させるので、停止後の状態に影響しない。

## 7. 不変条件

到達可能なすべての状態で成り立つ。初期状態で成立し、すべての遷移で保存されることを証明する。

| ID | 不変条件 |
| --- | --- |
| I-1 | `seq ≤ SEQ_MAX`、`now ≤ TIME_MAX`、すべての w で `gen(w) ≤ GEN_MAX` |
| I-2 | mailbox と Pending の slot に現れる通し番号は、すべて `seq` 未満で、互いに異なる |
| I-3 | すべての w で `|mailbox(w)| ≤ cap(w)`。mailbox の通し番号は先頭から狭義に増加する |
| I-4 | mailbox(w) のすべての `(s, m)` について `Accepts(w, m)` |
| I-5 | stage が Initializing または Running であるワーカーは高々1つで、`running` と一致する |
| I-6 | `w ∈ queue ⇔ Live(w) ∧ (stage(w) = Created ∨ (stage(w) = Ready ∧ pending(w) ≠ ∅))`。queue に重複はない |
| I-7 | `phase = Stopping(_) ⇒ running ≠ None`。`phase = Stopped(_) ⇒ running = None ∧ queue = [] ∧ すべての w で ¬Live(w)` |
| I-8 | `slot(v, x) = Pending(s, g, r) ⇒ Live(v) ∧ g = lastTerminated(x)` |
| I-9 | `¬up(s) ⇒ history(s) = [] ∧ subtree(s) のすべてのワーカーが ¬Live ∧ subtree(s) のすべての Supervisor が ¬up` |
| I-10 | すべての s で `|history(s)| ≤ R(s)`。history の要素はすべて `now` 以下 |
| I-11 | `|outbox| ≤ K_out` |

I-7 の後半は、TickBegin と TickEnd の間を除いて `running = None` であることと合わせて読む。

## 8. 遷移とトレースの性質

状態の不変条件では述べられない性質である。遷移の前後の関係、または観測イベントの列について述べる。

| ID | 性質 |
| --- | --- |
| S-1 | どの遷移でも `gen(w)` は減らない。`valid(p)` が偽になった Pid は、以後ずっと偽である |
| S-2 | 同じ通し番号を持つイベントが、StepBegan に2回現れることはない |
| S-3 | 同じ世代 (w, g) の StepBegan に現れる通し番号は、狭義に増加する |
| S-4 | `Exited(w, g, _)` の後に、`StepBegan(w, g, _)` は現れない |
| S-5 | slot が Empty から Pending になるのは、対象の `Exited` を出した遷移の中だけである。Pending が Empty に戻るのは、監視者への引渡しか、監視者の世代の終了だけである |
| S-6 | `Restarted(w, g)` の直後、世代 (w, g) は Created で、mailbox は空、slot はすべて Empty である |
| S-7 | Supervisor s の一回の稼働期間において、任意の時刻 t について、時刻が `(t − W(s), t]` にある s の子の再起動は R(s) 回以下である |
| S-8 | `Exited(w, g, Shutdown)` の世代に対して、decide は呼ばれない |
| S-9 | `Escalated(s)` を含む遷移の後、subtree(s) で Live なワーカーの世代番号は、遷移の前より真に大きい |
| S-10 | Drained に現れる出力の列を連結したものは、受理された CtxEmit の出力を受理順に並べた列の接頭辞である |

S-7 の「稼働期間」は、`up(s)` が真であり続け、その間に s または祖先の SupRestarted が現れない極大の区間である。

### 8.1 証明目標との対応

| 証明目標 | 本書での言明 |
| --- | --- |
| P-01 | I-1、S-1 |
| P-02 | I-5 |
| P-03 | I-6、S-4 |
| P-04(モデル段階) | I-4 |
| P-05 | I-3、S-3 |
| P-06 | I-2、S-2 |
| P-07 | I-8、S-5 |
| P-08 | S-1、S-6 |
| P-09 | I-10、S-7、S-8 |
| P-10 | I-3、I-6、I-10、I-11。slot の数は型で固定 |
| P-12 | I-7、I-9、S-9 |
| P-16 | S-3 |
| P-17 | I-11、S-10 |

## 9. 有界待ち(P-11)

`pick` を「queue の先頭」とする。以下の定理は、σ から始まる整形式なホスト操作の列について述べる。

**前提。** 対象の世代を (w, g) とする。考える列の全体を通じて次が成り立つとする。

- (A1) `phase = Active` である。
- (A2) 世代 (w, g) が Live である。

**BW-1(実行の有界待ち)。** σ で `running = None`、w が queue の位置 k(先頭を 0)にあるとする。(A1) と (A2) の下で、列に含まれる `tick` のうち、最初の k+1 回のどれかが w を選ぶ。

根拠は次のとおり。queue への追加は末尾だけである。w が queue から除かれるのは、選ばれたときか、世代が終了したときだけである。w が queue にある限り queue は空でないので、`tick` は必ず誰かを選ぶ。

**BW-2(引渡しの有界待ち)。** σ で、e が (w, g) の保留イベントであり、e より通し番号の小さい (w, g) の保留イベントが j 個あるとする。(A1) と (A2) の下で、e は、σ 以後の (w, g) の j+1 回目の step(init を除く)で引き渡される。

根拠は次のとおり。σ 以後に生じるイベントの通し番号は e より大きい。slot の上書きは通し番号を変えない。

e が Pending の slot である場合、引き渡される Down の内容は、引渡しの時点の slot の内容である。BW-2 が保証するのは slot の引渡しであり、個々の終了イベントの引渡しではない。

**BW-3(合成)。** BW-1 と BW-2 の条件の下で、e は、列に含まれる `tick` のうち、最初の

    (k + 1) + (j + c) · n

回のどれかで引き渡される。c は σ で stage(w) = Created なら 1、そうでなければ 0 である。n はワーカーの総数である。

根拠は次のとおり。w は k+1 回以内に最初に選ばれる。step の後、保留イベントがあれば w は queue の末尾に入り、その位置は n−1 以下である。したがって、以後の各 step は n 回以内の `tick` で実行される。

ホストが `tick` を呼ばなければ、何も進まない。定理は `tick` の回数についてのものであり、時間についてのものではない。

## 10. 実装との対応

Rattle の実装は、具体状態から Σ への写像 α を定める。各操作の契約で、次を証明する。

| 実装の操作 | 契約 |
| --- | --- |
| `Runtime::new` | 結果が Ok なら `α(new) = σ₀` |
| `Context::send`、`send_to` | `α(new), 結果 = step(α(old), CtxSend(…))` |
| `Context::emit` | `α(new), 結果 = step(α(old), CtxEmit(…))` |
| `Runtime::advance`、`inject`、`drain`、`shutdown` | 対応する入力1つについて同じ |
| `Runtime::tick` | 整形式な入力列 `TickBegin; ops; TickEnd(r)` が存在して、α(new) はその列を α(old) に順に適用した結果に等しい |

実装は不変条件 I-1〜I-11 に加えて、表現に固有の不変条件(リングバッファの添字の範囲など)を保つ。

カウンタの上限は、実装では整数型の最大値になる。`seq + 1` などの加算は、I-1 と枯渇の検査から、オーバーフローしないことを証明する。

`tick` の契約の述べ方(ghost の操作ログか、存在量化か)は、設計書 §14.1 の項目4と8の結果で決める。

## 11. 本書で確定した事項

設計書 v0.3.0-draft が未決としていた点、または定めていなかった点を、本書で次のように決めた。レビューで確認する。

| # | 事項 | 本書の定め | 理由 |
| --- | --- | --- | --- |
| 1 | Stopping 中の emit | 受理する(容量があれば) | Outbox は通し番号を使わず、停止後も取り出せる。emit を phase から独立させられる |
| 2 | Stopping を検知した step の世代の終了理由 | step の結果のとおり。Next なら Shutdown | 観測イベントが事実と一致する |
| 3 | 送信の検査順 | WrongRuntime、Stopped、NotRunning / Gone、Full、枯渇 | 受理されない送信が停止を引き起こさない |
| 4 | 部分木の kill での notify | 部分木の外の監視者だけに記録 | 直後に失われる通知で通し番号を消費しない |
| 5 | カウンタの上限 | モデルのパラメータ | 小さな値で枯渇を試験・証明できる |
| 6 | `tick` の結果 | 終了時に Stopped なら Stopped | 設計書 §6.2 に合わせる。step を実行したかは観測イベントで分かる |
| 7 | Supervisor の `up` | 状態として持つ | 再起動されなかった Supervisor の部分木を I-9 で述べる |
| 8 | 再起動履歴の刈り込み | 更新のたびに窓の外を捨てる | 上限 R を保つ |
| 9 | notify の順序 | 監視者の宣言順 | 決定性 |
| 10 | `drain` | Outbox の全体を返す | 最も単純 |
| 11 | 停止済みへの `shutdown` | 何もしない。停止理由は最初のものを保つ | 冪等 |
| 12 | 終了処理中の枯渇 | 残りを打ち切って halt | 停止後の状態に影響しない |
| 13 | 整形式でない入力 | 状態を変えず Invalid | 遷移関数を全域にする |

項目4は、設計書 §7.5 の手順1(「各 kill は §7.3 の手順1と2を行う」)を精密にしたものである。観測できる結果は同じである。

## 12. 次の作業

- 本書のレビュー。特に §11 の13項目。
- AnTT の抽象モデルを、本書の §1〜§5 に一対一で対応させて書く。
- I-1〜I-11 を証明する。次に S-1〜S-10、最後に BW-1〜BW-3。
- 小さなツリーと小さなカウンタ上限で、設計書 §12.1 の試験シナリオの期待値をモデルから求める。
