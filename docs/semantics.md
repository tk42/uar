# UAR Core Semantics

**Version:** 0.2.0-draft
**作成日:** 2026-12-31
**状態:** v0.1.0-draft のレビューを反映した改訂版。仕様の固定候補
**対応する設計書:** `docs/design.md` v0.4.0-draft(v0.3.1-draft からの設計書の変更は本書に及ばない)
**検証:** §1〜§5 に対応する AnTT のモデルが `proofs/src/Uar/` にあり、具体例で評価している。不変条件と性質(§7〜§9)の言明は、すべてモデルの上で証明した。述べ方を変えたものと、その対応は `docs/phase1.md` に記録してある。Rattle の実装はまだ存在しない。

---

## 0. 位置づけ

本書は UAR の参照意味論を定める。AnTT の抽象モデルと Rattle の実装は、どちらも本書を仕様とする。設計書と本書が食い違う場合、意味論については本書を正とし、設計書を直す。

意味論は、状態 Σ と、決定的な遷移関数 `step` で与える(§3)。アプリケーションのコードはモデルに含めない。アクターが step の中で行う操作と、step が返す結果は、モデルにとって入力である。

本書の手続きは擬似コードで書く。`:=` は状態の更新、`obs(...)` は観測イベントの追加を表す。

### 0.1 v0.1.0-draft からの変更

| 論点 | v0.1.0-draft | 本版 |
| --- | --- | --- |
| Pid の非復活(S-1) | 「偽になった Pid は以後ずっと偽」 | 一度有効になり、その後無効になった Pid について述べる。Runtime の存続期間内に限る |
| runtime 識別子 | 同時に存在する Runtime 間で一意 | 古いアドレスが残る間は再利用しない、を契約に追加 |
| halt | ワーカーだけ終了 | Supervisor の稼働期間も終了させる |
| 出力 | 一種類 | 内部出力、観測イベント、ホスト向け出力に分離 |
| tick の対応 | 最終状態の一致 | 実行したアクターと世代、ctx 操作の列と結果、最終状態、観測イベントの一致 |
| Accepts | ファサードなしなら恒真 | アプリケーションが必ず定義する。恒真を既定にしない |
| Down の終了理由 | 世代だけ保証 | 理由も実際の終了と一致する |
| イベントの順序(S-3) | 同一世代内 | 同じワーカーの世代を跨いで成り立つ |
| 再起動予算(S-7) | 再起動の回数 | 試行を数える。完了した試行と中断した試行を区別 |
| Outbox | 接頭辞の関係 | 排出済みと残りを合わせると受理済みの列に等しい |
| TickEnd | 結果の種類を検査しない | 実行の種類に合う結果だけを受け付ける |
| 適合条件 | `#[total]` のみ | 決定性と共有可変状態の禁止を別に定義 |

v0.1.0-draft の §11 の13項目は、レビューで承認されたので確定とする。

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

### 1.2 型と受理述語

    Msg, Out, St, Code                 メッセージ、出力、アクターの状態、失敗コード
    accepts : Worker × Msg → Bool      子 w がメッセージ m を受け付けるか

`Accepts(w, m)` は `accepts(w, m) = true` を表す。

`accepts` はアプリケーションが必ず定義する。型付きファサードの有無によらない。恒真を既定にしない。たとえば、Increment を受けるワーカー A と、Save を受けるワーカー B がある場合は次のようになる。

    accepts(A, Increment) = true      accepts(A, Save) = false
    accepts(B, Increment) = false     accepts(B, Save) = true

Kernel の送信は `Accepts` を事前条件とする(§3.1)。事前条件を満たす手段は3つある。

| 手段 | 内容 |
| --- | --- |
| 型付きファサード | `Addr<M>` と `Pid<M>` の型から静的に成り立つ |
| 呼び出し側の証明 | 送信箇所ごとに証明義務として解消する |
| 検査付き送信 | Kernel の上の薄い層が `accepts` を実行時に評価し、偽なら Rejected(m) を返して Kernel を呼ばない |

検査付き送信の Rejected は Kernel のモデルの外にある。Rejected のとき、モデルの遷移は起きない。

P-04 の定理は、与えられた `accepts` に対して相対的である。`accepts` を恒真にすれば定理は成り立つが、誤配送については何も述べなくなる。サンプルでは、ワーカーごとに受け付けるメッセージを限定した `accepts` を定義する。

### 1.3 Config と上限

    rid    : RuntimeId                 ホストが与える runtime 識別子
    K_out  ∈ ℕ                         Outbox の容量
    GEN_MAX, SEQ_MAX, TIME_MAX ∈ ℕ     カウンタの上限

カウンタの上限はモデルのパラメータとする。実装では整数型の最大値になる。モデルと試験では小さな値を与えて、枯渇を直接起こせるようにする。

**runtime 識別子の契約。** ホストは次を守る。UAR はこれを検証しない。

- 同時に存在する Runtime には、異なる識別子を与える。
- ある識別子で作られたアドレス(Addr または Pid)が残っている間は、その識別子を別の Runtime に再利用しない。

2つ目が破られると、以前の Runtime の Pid が、新しい Runtime で有効な Pid として通用し得る。本書の定理は、一つの Runtime の存続期間の中について述べる。

### 1.4 識別子とアドレス

    Gen  = {0, …, GEN_MAX}
    Seq  = {0, …, SEQ_MAX}
    Time = {0, …, TIME_MAX}

    Addr = (rid : RuntimeId, w : Worker)
    Pid  = (rid : RuntimeId, w : Worker, g : Gen)
    Dest = ToAddr(Addr) | ToPid(Pid)

### 1.5 終了理由と方針関数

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

    Decision = Stop | Restart | Escalate

    policy(mode, class, history, now, R, W) : Decision =
      ¬wants(mode, class)                          → Stop
      |[t ∈ history | now − t < W]| ≥ R            → Escalate
      それ以外                                      → Restart

`policy` は純粋関数である。v0.1 の遷移は ResourceExceeded を発生させない。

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

      ghost emitted : list Out         受理された emit の出力を受理順に並べた列
      ghost drained : list Out         Drain で排出した出力を排出順に並べた列
    }

    StopReason = HostShutdown | RootRestartLimit | CounterExhausted

    WState = {
      gen   : Gen                      現在世代、または最後の世代の番号
      life  : NoGen | Live(stage, mailbox, slots)
      ghost lastReason : Option Reason 最後に終了した世代の終了理由
    }
    stage   = Created | Initializing | Ready(St) | Running
    mailbox : list (Seq × Msg)
    slots   : watches(w) → Slot
    Slot    = Empty | Pending(Seq, Gen, Reason)

    SState = {
      up      : Bool                   稼働期間の中にあるか
      history : list Time              再起動試行の時刻
    }

`ghost` と書いた成分は、性質を述べるためだけにある。遷移の結果に影響しない。実装は実行時に保持しなくてよい。実行時のカウンタも増やさない。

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

    phase = Active, now = 0, seq = 0, running = None
    outbox = [], emitted = [], drained = []
    すべての w : gen = 0, life = Live(Created, [], すべて Empty), lastReason = None
    すべての s : up = true, history = []
    queue = 宣言順に並べた全ワーカー

Runtime の生成ではアプリケーションのコードを実行しない。

## 3. 入力と出力

### 3.1 入力

入力は2種類ある。step 入力は `tick` の内部を構成し、ホスト入力はホスト操作1つに対応する。

    StepInput =
      | TickBegin
      | CtxSend(dest : Dest, m : Msg)      事前条件: Accepts(dest.w, m)
      | CtxEmit(o : Out)
      | TickEnd(r : StepResult)

    HostInput =
      | Advance(dt : ℕ)
      | Inject(a : Addr, m : Msg)          事前条件: Accepts(a.w, m)
      | Drain
      | Shutdown

    StepResult = InitOk(St) | InitErr(Code) | Next(St) | Stop | Fail(Code)

`Accepts` を満たさない送信は、入力として存在しない。モデルでは入力の型に証明を持たせ、実装では送信の事前条件とする。

### 3.2 三種類の出力

出力は、宛先ごとに3種類に分ける。

    Host   <-- HostOutput, Observation --   Kernel   -- InternalOutput -->   Actor
                                                     <-- StepResult ------

| 種類 | 宛先 | 内容 |
| --- | --- | --- |
| InternalOutput | アクター | 状態、イベント、送信と emit の結果 |
| Observation | ホスト | 実行、終了、再起動、停止の記録。識別子と理由だけを含む |
| HostOutput | ホスト | ホスト操作の結果 |

    InternalOutput =
      | StartInit(w, pid)              init を実行せよ
      | StartStep(w, St, Event)        step を実行せよ。状態とイベントの所有権を渡す
      | NoStep                         実行するものがない
      | SendResult                     CtxSend の結果
      | EmitResult                     CtxEmit の結果
      | Done                           TickEnd の結果

    Event      = Message(Msg) | Down(target : Worker, g : Gen, reason : Reason)
    SendResult = Accepted | Full(Msg) | NotRunning(Msg) | Gone(Msg)
               | WrongRuntime(Msg) | Stopped(Msg)
    EmitResult = Accepted | Full(Out)

アクターが所有する状態とメッセージは、InternalOutput と StepResult の中だけを移動する。Observation と `tick` の HostOutput には現れない。所有権は次のように動く。

- StartStep で、状態とイベントが Kernel からアクターへ移る。
- StepResult の Next と InitOk で、状態がアクターから Kernel へ戻る。
- CtxSend と CtxEmit で、メッセージと出力がアクターから Kernel へ移る。失敗した場合は結果に包まれてアクターへ戻る。

    Observation =
      | StepBegan(w, g, kind)          kind = Init | Msg(seq) | Down(seq, target, tg, reason)
      | StepEnded(w, g, outcome)       outcome = InitOk | InitErr(Code) | Next | Stop | Fail(Code)
      | Exited(w, g, Reason)
      | Decided(s, c, Decision)        Supervisor s が子 c について方針関数を適用した
      | SupExited(s)                   Supervisor s が RestartLimit で終了した
      | Restarted(w, g)                ワーカー w の新しい世代 g を登録した
      | SupRestarted(s)                Supervisor s の部分木の再起動が完了した
      | RuntimeStopped(StopReason)

    HostOutput =
      | TickResult    = Progress | Idle | Stopped(StopReason)
      | AdvanceResult = Ok | Stopped(StopReason)
      | SendResult                     Inject の結果。拒否されたメッセージはホストへ戻る
      | Drained(list Out)
      | ShutdownResult = Stopped(StopReason)

遷移関数は次の型を持つ。

    step : Σ × StepInput → Σ × InternalOutput × list Observation
    step : Σ × HostInput → Σ × HostOutput    × list Observation

### 3.3 ホスト操作と整形式な入力列

| ホスト操作 | 入力の列 |
| --- | --- |
| `tick()` | TickBegin。内部出力が NoStep ならそれで終わる。StartInit なら続けて TickEnd(InitOk または InitErr)。StartStep なら CtxSend と CtxEmit を0回以上、続けて TickEnd(Next、Stop、Fail のいずれか) |
| `advance(dt)` | Advance(dt) |
| `inject(a, m)` | Inject(a, m) |
| `drain()` | Drain |
| `shutdown()` | Shutdown |

この形に従う列を整形式と呼ぶ。整形式でない入力に対して、`step` は状態を変えずに Invalid を返す。たとえば、`running = None` のときの CtxSend、init の実行中の CtxSend、実行の種類に合わない TickEnd である。不変条件は Invalid でも保たれる。以下、整形式な入力だけを扱う。

ホスト操作が返す観測イベントは、対応する入力列の観測イベントを順に連結したものである。

**ホスト向け出力の規則。** 停止に関する結果は、操作の終了時の phase で一律に決める。

| 操作 | 結果 |
| --- | --- |
| `tick` | 終了時に `phase = Stopped(r)` なら Stopped(r)。そうでなく step か init を実行したなら Progress。そうでなければ Idle |
| `advance` | 終了時に `phase = Stopped(r)` なら Stopped(r)。そうでなければ Ok |
| `shutdown` | 常に Stopped(r)。この呼び出しで停止したなら r = HostShutdown、すでに停止していたなら元の理由 |
| `inject` | SendResult。停止は Stopped(m) として現れる |
| `drain` | Drained |

`tick` が Stopped を返したとき、その呼び出しで step を実行したかどうかは、観測イベントの StepBegan の有無で分かる。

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

検査の順序は上のとおりとする。

- 別の Runtime のアドレスは、phase によらず WrongRuntime になる。アドレスが誤っていることは、Runtime の状態より先に報告する。
- 満杯の検査を枯渇の検査より先に行うので、受理されない送信が停止を引き起こすことはない。

失敗した送信は状態を変えない。ただし手順5は phase を変える。

実装は、アドレスの ChildId が範囲外の場合も WrongRuntime を返す。runtime 識別子の契約が破られても、メモリ安全性を保つためである。

### 4.3 endGeneration

    endGeneration(w, reason):                    事前条件: Live(w)
      g := worker(w).gen
      w の状態、mailbox を破棄する
      worker(w).life := NoGen                    slots もここで失われる
      worker(w).lastReason := Some(reason)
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
      subtree(s) のワーカー x を宣言順に: startWorker(x)
      obs(SupRestarted(s))

`SupRestarted(s)` は、部分木のすべてのワーカーを登録し終えた後に出す。途中で停止に移行した場合は出ない。

### 4.6 decide と escalate

    decide(s, c, reason):                        c は s の子
      d := policy(restart(c), classify(reason), history(s), now, R(s), W(s))
      obs(Decided(s, c, d))
      d = Stop     のとき: 戻る
      d = Escalate のとき: escalate(s)
      d = Restart  のとき:
        history(s) := [t ∈ history(s) | now − t < W(s)] ++ [now]
        c がワーカーなら startWorker(c)、Supervisor なら startSubtree(c)

    escalate(s):
      K := subtree(s) の Live なワーカーを、宣言順の逆に並べた列
      K の各 x について: g_x := worker(x).gen; endGeneration(x, Shutdown)
      K の各 x について(同じ順): notify(x, g_x, Shutdown)
      s と subtree(s) のすべての Supervisor について: up := false; history := []
      obs(SupExited(s))
      s = root なら halt(RootRestartLimit); 戻る
      decide(parent(s), s, RestartLimit)

**再起動の試行。** `Decided(s, c, Restart)` を、s による再起動の試行と呼ぶ。試行は次のどちらかになる。

- **完了:** 同じ遷移の中で、c がワーカーなら `Restarted(c, _)`、Supervisor なら `SupRestarted(c)` が続く。
- **中断:** 世代番号の枯渇で停止に移行する。同じ遷移の中で `RuntimeStopped(CounterExhausted)` が続く。

どちらの試行も履歴に記録し、予算を消費する。中断した試行の後は Runtime が停止するので、以後の判定には影響しない。

**履歴。** `history` は、窓の外に出た試行を捨てながら更新する。論理時刻は減らないので、捨てた試行が後で数えられることはない。`policy` が Restart を返すのは窓内の試行が R(s) 未満のときだけなので、長さは R(s) を超えない。

**予算は時間窓についての制限である。** 累積の再起動回数は制限しない。ホストが論理時刻を進め続ければ、古い試行は窓の外に出る。失敗し続ける子は、窓ごとに R 回まで、いつまでも再起動され得る。再起動を恒久的に止めたい場合は、ホストが観測イベントを見て `shutdown` を呼ぶ。

**部分木の kill と通知。** `escalate` は部分木のワーカーをすべて終了させてから notify する。このため、部分木の中の監視者には通知が記録されず、通し番号も消費しない。記録しても直後に監視者自身が終了して失われるので、観測できる結果は変わらない。

**停止性。** `decide` と `escalate` の相互再帰は、s が根に向かって進むので、ツリーの深さ以内で止まる。1回の遷移に含まれる再起動の試行は高々1回である。

### 4.7 terminate と halt

    terminate(w, reason):                        ワーカーの世代の終了処理。phase = Active
      g := worker(w).gen
      endGeneration(w, reason)
      notify(w, g, reason)
      decide(parent(w), w, reason)

    halt(r):                                     事前条件: running = None
      Live なワーカー x を宣言順の逆に: endGeneration(x, Shutdown)
      すべての Supervisor について: up := false; history := []
      queue := []
      phase := Stopped(r)
      obs(RuntimeStopped(r))

`halt` は notify も decide も呼ばない。新しい通し番号も世代番号も必要としない。すべての Supervisor の稼働期間を終わらせる。Outbox は変更しない。

## 5. 遷移

### 5.1 TickBegin

    事前条件: running = None
      phase = Stopped(_)      → 内部出力 NoStep。状態は不変
      queue = []              → 内部出力 NoStep。状態は不変
      それ以外:
        w := pick(σ)          queue の要素。Round Robin では先頭
        queue から w を除く
        g := worker(w).gen
        stage(w) = Created のとき:
          stage(w) := Initializing; running := Some(w)
          obs(StepBegan(w, g, Init))
          内部出力 StartInit(w, Pid(rid, w, g))
        stage(w) = Ready(st) のとき:
          e := nextEvent(w)                      不変条件 I-6 により存在する
          e がメッセージ (s, m) なら mailbox(w) の先頭を除く
          e が slot(w, x) = Pending(s, tg, r) なら slot(w, x) := Empty
          stage(w) := Running; running := Some(w)
          obs(StepBegan(w, g, …))
          内部出力 StartStep(w, st, e に対応する Event)

`pick` は遷移関数の引数である。安全性の性質は、queue の要素を返す任意の `pick` について成り立つ。

内部出力が NoStep のとき、`tick` は TickBegin だけで完結する。TickEnd は続かない。

### 5.2 CtxSend と CtxEmit

    CtxSend(dest, m):      事前条件: running = Some(w), stage(w) = Running
      内部出力 deliver(dest, m)

    CtxEmit(o):            事前条件: running = Some(w), stage(w) = Running
      |outbox| = K_out     → 内部出力 Full(o)
      それ以外              → outbox := outbox ++ [o]
                             emitted := emitted ++ [o]
                             内部出力 Accepted

init の実行中(stage = Initializing)は、どちらも Invalid である。

CtxEmit は phase に依存しない。Stopping の間も、容量があれば出力を受理する。Outbox への書き込みは外部 I/O ではなく有界キューへの追加であり、通し番号を使わず、Runtime の停止後も取り出せるためである。

自分宛ての送信は、stage が Running なので enqueue されない。TickEnd で扱う。

### 5.3 TickEnd

    TickEnd(r):            事前条件: running = Some(w)
      結果の種類の検査:
        stage(w) = Initializing のとき、r は InitOk か InitErr でなければ Invalid
        stage(w) = Running      のとき、r は Next、Stop、Fail のいずれかでなければ Invalid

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

      phase = Stopping(sr) のとき:               I-7 により stage(w) は Running だった
        r = Next(st):    stage(w) := Ready(st)
        r = Stop:        endGeneration(w, Normal)
        r = Fail(c):     endGeneration(w, Failed(c))
        halt(sr)

      内部出力 Done

Stopping のとき、step の結果は事実のとおりに記録する。Stop や Fail を返した世代は、その理由で終了する。ただし notify も decide も行わない。Next を返した世代は、直後の `halt` で Shutdown として終了する。

Stopping は CtxSend の中でしか始まらないので、init の実行中に Stopping になることはない(I-7)。この到達不能な組合せに対して、モデルは Invalid を返す。

### 5.4 Advance

    事前条件: running = None
      phase = Stopped(_)       → 状態は不変
      dt > TIME_MAX − now      → halt(CounterExhausted)
      それ以外                  → now := now + dt

`dt = 0` は何もしない。結果は §3.3 の規則で決まる。

### 5.5 Inject

    事前条件: running = None
      res := deliver(ToAddr(a), m)
      phase = Stopping(sr) なら halt(sr)         deliver が枯渇を検知した場合
      結果 res

### 5.6 Drain

    事前条件: running = None
      結果 Drained(outbox)
      drained := drained ++ outbox
      outbox := []

Drain は phase に依存しない。

### 5.7 Shutdown

    事前条件: running = None
      phase = Stopped(_)       → 状態は不変
      それ以外                  → halt(HostShutdown)

停止理由は最初のものを保つ。結果は §3.3 の規則で決まる。

## 6. カウンタ枯渇

枯渇を検知する箇所と、そのときの結果をまとめる。

| カウンタ | 検知する箇所 | 結果 |
| --- | --- | --- |
| 通し番号 | CtxSend の中の deliver | 送信は Stopped(m)。phase は Stopping。TickEnd で halt |
| 通し番号 | Inject の中の deliver | 送信は Stopped(m)。同じ遷移の中で halt |
| 通し番号 | notify(slot が Empty から Pending になる時) | 終了処理の残りを打ち切り、halt |
| 世代番号 | startWorker | 再起動の試行を中断し、halt |
| 論理時刻 | Advance | halt |

Stopping が現れるのは、CtxSend が枯渇を検知してから、その step の TickEnd までの間だけである。他の箇所では、検知と同じ遷移の中で Stopped まで進む。どの場合も、`halt` が実行される時点で Running の世代は存在しない。

`halt` に至るまでに一部だけ進んだ処理(一部の slot の更新、一部のワーカーの登録)は、`halt` がすべての世代を終了させるので、停止後の状態に影響しない。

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
| I-7 | `phase = Stopping(_) ⇒ running = Some(w) ∧ stage(w) = Running`。`phase = Stopped(_) ⇒ running = None ∧ queue = [] ∧ すべての w で ¬Live(w) ∧ すべての s で ¬up(s)` |
| I-8 | `slot(v, x) = Pending(s, g, r) ⇒ Live(v) ∧ g = lastTerminated(x) ∧ lastReason(x) = Some(r)` |
| I-9 | `¬up(s) ⇒ history(s) = [] ∧ subtree(s) のすべてのワーカーが ¬Live ∧ subtree(s) のすべての Supervisor が ¬up` |
| I-10 | すべての s で `|history(s)| ≤ R(s)`。history の要素はすべて `now` 以下 |
| I-11 | `|outbox| ≤ K_out` |
| I-12 | `drained ++ outbox = emitted` |

I-12 は、受理された出力が Runtime の中で重複も消失もしないことを表す。同じ値の出力は列の中の位置で区別されるので、証明用の識別子は要らない。

## 8. 遷移とトレースの性質

状態の不変条件では述べられない性質である。遷移の前後の関係、または観測イベントの列について述べる。すべて、一つの Runtime の存続期間の中についての言明である。

| ID | 性質 |
| --- | --- |
| S-1 | どの遷移でも `gen(w)` は減らない。ある時点で `valid(p)` が真であり、その後の時点で偽になった Pid は、それ以後ずっと偽である |
| S-2 | 同じ通し番号を持つイベントが、StepBegan に2回現れることはない |
| S-3 | 同じワーカー w の StepBegan に現れる通し番号は、世代を跨いで狭義に増加する |
| S-4 | `Exited(w, g, _)` の後に、`StepBegan(w, g, _)` は現れない |
| S-5 | slot が Empty から Pending になるのは、対象の `Exited` を出した遷移の中だけである。Pending が Empty に戻るのは、監視者への引渡しか、監視者の世代の終了だけである |
| S-6 | `StepBegan(v, _, Down(_, x, tg, r))` が現れるとき、それより前に `Exited(x, tg, r)` があり、それは x についての最後の Exited である |
| S-7 | `Restarted(w, g)` の直後、世代 (w, g) は Created で、mailbox は空、slot はすべて Empty である |
| S-8 | Supervisor s の一回の稼働期間において、任意の時刻 t について、時刻が `(t − W(s), t]` にある s の再起動の試行は R(s) 回以下である。中断した試行は、Runtime の存続期間を通じて高々1回である |
| S-9 | `Exited(w, g, Shutdown)` の世代に対して、decide は呼ばれない |
| S-10 | `SupExited(s)` を含む遷移の後、subtree(s) で Live なワーカーの世代番号は、遷移の前より真に大きい |
| S-11 | Drained として返された出力の列を、返された順に連結したものは `drained` に等しい |

補足は次のとおり。

- **S-1。** まだ発行されていない世代の Pid は、最初から偽であり、再起動によって真になる。S-1 が述べるのは、一度有効になった後で無効になった Pid である。
- **S-3。** 世代 g のイベントの通し番号は、g が Live の間に割り当てられる。次の世代のイベントはその後に割り当てられる。通し番号は単調なので、世代を跨いでも順序が保たれる。
- **S-8。** 「稼働期間」は、`up(s)` が真であり続け、その間に s または祖先の SupRestarted が現れない極大の区間である。試行、完了、中断の定義は §4.6 による。

### 8.1 証明目標との対応

| 証明目標 | 本書での言明 |
| --- | --- |
| P-01 | I-1、S-1 |
| P-02 | I-5 |
| P-03 | I-6、S-4 |
| P-04(モデル段階) | I-4 |
| P-05 | I-3、S-3 |
| P-06 | I-2、S-2 |
| P-07 | I-8、S-5、S-6 |
| P-08 | S-1、S-7 |
| P-09 | I-10、S-8、S-9 |
| P-10 | I-3、I-6、I-10、I-11。slot の数は型で固定 |
| P-12 | I-7、I-9、S-10 |
| P-16 | S-3 |
| P-17 | I-11、I-12、S-11 |

## 9. 有界待ち(P-11)

`pick` を「queue の先頭」とする。以下の定理は、σ から始まる整形式なホスト操作の列について述べる。どれも「必要な回数以上の `tick` が列に含まれるなら」という形の言明である。ホストが `tick` を呼ばなければ、何も進まない。

**前提。** 対象の世代を (w, g) とする。考える列の全体を通じて次が成り立つとする。

- (A1) `phase = Active` である。
- (A2) 世代 (w, g) が Live である。

**BW-1(実行の有界待ち)。** σ で `running = None`、w が queue の位置 k(先頭を 0)にあるとする。(A1) と (A2) が成り立ち、列が k+1 回以上の `tick` を含むなら、最初の k+1 回の `tick` のどれかが w を選ぶ。

根拠は次のとおり。queue への追加は末尾だけである。w が queue から除かれるのは、選ばれたときか、世代が終了したときだけである。w が queue にある限り queue は空でないので、`tick` は必ず誰かを選ぶ。

**BW-2(引渡しの有界待ち)。** σ で、e が (w, g) の保留イベントであり、e より通し番号の小さい (w, g) の保留イベントが j 個あるとする。(A1) と (A2) が成り立ち、列が (w, g) の step(init を除く)を j+1 回以上含むなら、e はその j+1 回目の step で引き渡される。

根拠は次のとおり。σ 以後に生じるイベントの通し番号は e より大きい。slot の上書きは通し番号を変えない。

e が Pending の slot である場合、引き渡される Down の内容は、引渡しの時点の slot の内容である。BW-2 が保証するのは slot の引渡しであり、個々の終了イベントの引渡しではない。

**BW-3(合成)。** BW-1 と BW-2 の条件の下で、N を

    N = (k + 1) + (j + c) · n

とする。c は σ で stage(w) = Created なら 1、そうでなければ 0 である。n はワーカーの総数である。(A1) と (A2) が成り立ち、列が N 回以上の `tick` を含むなら、最初の N 回の `tick` のどれかで e が引き渡される。

根拠は次のとおり。w は k+1 回以内に最初に選ばれる。step の後、保留イベントがあれば w は queue の末尾に入り、その位置は n−1 以下である。したがって、以後の各 step は n 回以内の `tick` で実行される。

定理は `tick` の回数についてのものであり、時間についてのものではない。

## 10. 実装との対応と適合条件

### 10.1 抽象化写像

Rattle の実装は、具体状態から Σ への写像 α を定める。ghost 成分(`emitted`、`drained`、`lastReason`)は、実装の ghost フィールドに対応させるか、ghost 成分を除いた Σ への写像として述べる。どちらにするかは、設計書 §14.1 の項目8の結果で決める。

実装は不変条件 I-1〜I-12 に加えて、表現に固有の不変条件(リングバッファの添字の範囲など)を保つ。カウンタの上限は、実装では整数型の最大値になる。`seq + 1` などの加算は、I-1 と枯渇の検査から、オーバーフローしないことを証明する。

### 10.2 操作ごとの契約

単一の入力に対応する操作は、遷移関数との一致を契約とする。出力と観測イベントも一致させる。

| 実装の操作 | 契約 |
| --- | --- |
| `Runtime::new` | 結果が Ok なら `α(new) = σ₀` |
| `Context::send`、`send_to` | `(α(new), 結果, 観測) = step(α(old), CtxSend(…))` |
| `Context::emit` | `(α(new), 結果, 観測) = step(α(old), CtxEmit(…))` |
| `advance`、`inject`、`drain`、`shutdown` | 対応するホスト入力1つについて同じ |

### 10.3 tick の契約

`tick` は、最終状態の一致だけでは足りない。途中で誤ったアクターを実行したり、誤ったイベントを渡したりしても、最終状態が偶然一致する可能性を排除できないためである。次の4つの一致を要求する。

1. **実行したアクターと世代。** 実装が呼び出した init または step は、TickBegin の内部出力が指す w のものであり、渡した引数(Pid、または状態とイベント)はその内部出力に等しい。
2. **ctx 操作の列と結果。** step の中で実際に行われた ctx 操作の列を `(in₁, res₁), …, (inₖ, resₖ)` とすると、各 i について、モデルが `inᵢ` に対して返す内部出力は `resᵢ` に等しい。
3. **最終状態。** α(new) は、下の列を α(old) に順に適用した結果に等しい。
4. **観測イベント。** `tick` が返す観測イベントの列は、下の列の各遷移の観測イベントを順に連結したものに等しい。

適用する列は次のとおり。

    (σ₁, out) := step(α(old), TickBegin)

    out = NoStep のとき:
      アクターのコードは呼ばれない。ctx 操作の列は空。
      α(new) = σ₁ = α(old)。結果は Idle または Stopped。

    out = StartInit(w, pid) のとき:
      w の init を pid で1回だけ呼ぶ。ctx 操作の列は空。その結果を r とする。
      α(new) = step(σ₁, TickEnd(r)) の状態

    out = StartStep(w, st, e) のとき:
      w の step を (st, e) で1回だけ呼ぶ。その結果を r とする。
      σ₂ … σₖ₊₁ を、σᵢ₊₁ := step(σᵢ, inᵢ) の状態 として定める。
      α(new) = step(σₖ₊₁, TickEnd(r)) の状態

ctx 操作の列を実装の側で特定する方法として、ghost の操作ログを第一候補とする。ctx の各操作が、入力と結果を ghost のログに追記する。`tick` の事後条件は、このログについて上の4点を述べる。ghost のログが使えない場合の代替は、設計書 §14.1 の項目4と8の結果で決める。

### 10.4 アクターの適合条件

`#[total]` は、停止すること、panic しないこと、I/O をしないことを保証する。決定性と、共有可変状態を持たないことは保証しない。そこで、アクターの適合条件を次のように定める。

| ID | 条件 | 確認の手段 |
| --- | --- | --- |
| C-1 | init、step、および State・Message・出力の Drop が `#[total]` である | Rattle の検証 |
| C-2 | init と step の結果、および行う ctx 操作の列は、引数と ctx 操作の結果だけで決まる | 下記 |
| C-3 | アクターの外と共有する可変状態を持たない。static、スレッドローカル、アトミック、Mutex、参照カウントによる共有を、アクターの間でも、ホストとの間でも使わない | 下記 |
| C-4 | 外部コード(FFI)を呼ばない | Rattle の検証(実行ファイル定理の適用条件) |
| C-5 | State、Message、出力は、他のアクターやホストが所有するデータへの参照を含まない | 型の制約 |

C-2 と C-3 を Rattle の型や契約で機械的に強制できるかは未確認である。Phase 0 で確認する。強制できない間は、サンプルについてレビューで確認し、未検証の仮定として `docs/assumptions.md` に記録する。

定理がどの条件に依存するかは次のとおり。

| 定理 | 依存する条件 |
| --- | --- |
| I-1〜I-12、S-1〜S-11 | なし。モデルはアクターの振る舞いを任意の入力として扱う |
| BW-1〜BW-3 | なし |
| 実装との対応(§10.2、§10.3) | C-1、C-4。C-3 に反して Kernel の状態を別経路で変更できないこと |
| 公開操作の停止性(P-15) | C-1 と、設計書 §6.4 の仮定 |
| 同じホスト呼び出し列からの再生(設計書 T-11) | C-2、C-3 |

安全性の性質は、アクターが決定的でなくても成り立つ。決定性が要るのは、実行の再生と、モデルから求めた期待値との比較である。

## 11. 確定した事項と確認事項

### 11.1 確定した事項

v0.1.0-draft の §11 の13項目は、レビューで承認された。

| # | 事項 | 定め |
| --- | --- | --- |
| 1 | Stopping 中の emit | 受理する(容量があれば) |
| 2 | Stopping を検知した step の世代の終了理由 | step の結果のとおり。Next なら Shutdown |
| 3 | 送信の検査順 | WrongRuntime、Stopped、NotRunning / Gone、Full、枯渇 |
| 4 | 部分木の kill での notify | 部分木の外の監視者だけに記録 |
| 5 | カウンタの上限 | モデルのパラメータ |
| 6 | `tick` の結果 | 終了時に Stopped なら Stopped |
| 7 | Supervisor の `up` | 状態として持つ |
| 8 | 再起動履歴の刈り込み | 更新のたびに窓の外を捨てる |
| 9 | notify の順序 | 監視者の宣言順 |
| 10 | `drain` | Outbox の全体を返す |
| 11 | 停止済みへの `shutdown` | 何もしない。停止理由は最初のものを保つ |
| 12 | 終了処理中の枯渇 | 残りを打ち切って halt |
| 13 | 整形式でない入力 | 状態を変えず Invalid |

### 11.2 本版で新たに置いたもの

レビューの指摘を反映する中で、指摘に含まれていなかった点を次のように定めた。

| # | 事項 | 定め |
| --- | --- | --- |
| 1 | 検査付き送信の Rejected | Kernel のモデルの外に置く。Rejected のとき遷移は起きない |
| 2 | 観測イベントの再編 | NotRestarted と Escalated をやめ、Decided と SupExited にする。再起動の試行をトレースで数えられるようにするため |
| 3 | ghost 成分 | `emitted`、`drained`、`lastReason` を Σ に加える。実行時には保持しない |
| 4 | `SupRestarted` を出す時点 | 部分木の登録が完了した後 |
| 5 | Stopping かつ Initializing | 到達不能。モデルは Invalid を返す |
| 6 | 適合条件 C-2、C-3 の強制 | 機械的に強制できるかは Phase 0 で確認。それまでは未検証の仮定 |

## 12. 次の作業

本書をもって意味論を固定の候補とする。アーキテクチャの議論はここで止め、開発に進む。

1. **Phase 0(技術スパイク)。** 設計書 §14.1 の合否表に従い、ネイティブの x86-64 Linux で AnTT と Rattle を確認する。本書に関わる確認点は、ghost の操作ログ(§10.3)、ghost 成分の対応(§10.1)、C-2 と C-3 の強制(§10.4)である。
2. **Phase 1(AnTT モデル)。** 本書の §1〜§5 に一対一で対応させてモデルを書く。I-1〜I-12、次に S-1〜S-11、最後に BW-1〜BW-3 を証明する。
3. 小さなツリーと小さなカウンタ上限で、設計書 §12.1 の試験シナリオの期待値をモデルから求める。

Phase 0 の結果で本書を変える必要が生じた場合は、変更点と理由を §0.1 の形式で記録する。
