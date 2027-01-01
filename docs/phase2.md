# Phase 2 の進み具合

Phase 2 は、Actor Kernel を Rattle で書き、その操作が Phase 1 のモデル(`proofs/`)の手続きと一致することを証明する段階である(設計書 §14.3)。本書は、何を決めたか、何を証明したか、何がまだかを記録する。

**状態(2027-01-01):** 数の表現を決めた。実装とモデルの間に置く層(`refine/`)を作り、手続きの3つ(deliver、endGeneration、halt。Core Semantics §4.2、§4.3、§4.7)と、tick を除くホスト操作の4つ(advance、inject、drain、shutdown。§3.3)と、notify(§4.4)、startWorker と startSubtree(§4.5)、decide と escalate(§4.6)、terminate(§4.7)と、tick の入力の4つ(TickBegin、CtxSend、CtxEmit、TickEnd。§5.1〜§5.3)と、ホストから見た tick(§3.3)について、その層とモデルの一致を証明した。ホスト操作の列(モデルの `play` と `answers`)についても一致を証明した。これで、モデルの手続きとホスト操作はすべて `refine/` にある。さらに、モデルの上限の不変条件(I-1、I-11)と、操作の後はステップの外で Stopping でないことを、Kernel が到達する状態に移した。数で宣言した木(`Decl`)から、モデルの仕様(`Spec`)、番号付け(`Frame`)、整形式性(`WellFormed`)、Kernel の初期状態を作った。検査を通る宣言ならどれでも、これらについて一致と上限が成り立つことを示した。Rattle の側では、Core Semantics §4 の手続きのすべて(deliver、endGeneration、halt、notify、startWorker、startSubtree、decide、escalate、terminate)と、tick の入力の4つと、ホスト操作の5つ(tick、advance、inject、drain、shutdown)と、ホスト操作の列を書き、それぞれの契約を `refine/` の対応する手続きに対して述べて、VM でビルドと証明が通った(§2.1〜§2.5)。アクターは trait の実装として渡し、公理は使っていない(§2.5)。Kernel の最初の状態を作る関数を書き、そこから操作の列を行うとき、操作の `requires` が契約から出ることを示した。停止しないメソッドを持つアクターが検証済みビルドで拒否されることも確かめた(設計書 §12.1 の T-12。§2.6)。Kernel を、メッセージ、出力、アクターの状態の型についてジェネリックにした。境界は `Drop` だけで、メッセージと状態はコピーせずに動かす(§2.7)。

## 1. 決めたこと

### 1.1 数の表現

**モデルは単項の自然数のままにする。** Rattle の契約が見る数は AnTT のネイティブな自然数で、モデルの数とは別の型である(`docs/phase0.md` の項目8、`docs/phase1.md` §4)。モデルをネイティブな数へ書き換える案は採らない。

- 変換は1か所にまとまった。ネイティブな数を単項の数へ写す関数 `unary` と、モデルが使う数の判定と演算(`ltb`、`eqb`、加算、減算、列の長さ)がそれを通して一致するという補題を、`refine/src/Numbers.antt` に書いた。9宣言、約60行である。加算と減算は、上流の標準ライブラリ(`native.Bridge`)の補題から出した。
- deliver の証明で、数の変換のために書いたのは、判定1つにつき1行(`ap₂ … ∙ sym (…-agrees …)`)である。deliver は判定を3つ持つ(Mailbox の容量、通し番号の上限、Pid の世代)。
- モデルを書き換えると、Phase 1 の 1576 宣言(約17,800行、うち31モジュールが単項の数を使う)を直すことになる。加算と減算が計算で簡約される向きが、ネイティブな数と単項の数で違う。モデルの定理がネイティブコードに依存しないという性質(遅いカーネルの再検査で 0 項目)も失う。

### 1.2 層を1つ挟む

実装とモデルの間に、**ネイティブな数の上に書いた Kernel**(`refine/src/Kernel.antt`)を置く。

| 層 | 場所 | 数 | ワーカーの表し方 | 検査 |
| --- | --- | --- | --- | --- |
| モデル | `proofs/` | 単項 | 抽象的な型 `S.Worker` の値。状態は関数 `S.Worker → …` | GitHub Actions |
| ネイティブな数の上の Kernel | `refine/` | ネイティブ | 列の中の位置。状態は列 | GitHub Actions |
| 実装 | Rattle(`runtime/kernel`) | `u64`、`usize` | `Vec` の添字 | GitHub Actions(§5)、VM |

- Kernel の関数は、モデルの手続きを、同じ場合分けのまま書き直したものである。名前はモデルの名前に `c_` を付けた。
- Rattle の契約は、この層の関数に対して述べる。この層は Rattle の契約が見る型(ネイティブな数、列、`Option`、`Bool`)だけで書いてある。deliver では、層の定義の式を補題にしてタクティクの規則に加えると、契約の証明は既定のタクティクが解いた(§2.1)。
- モデルとの一致は、この層とモデルの間で証明する。Rattle に依存しないので、GitHub Actions で検査できる。VM を使うのは Rattle の側だけになる。

`refine/` は2つ目の AnTT のプロジェクトで、モデルと、上流のネイティブな数のライブラリを取り込み、`nat` 拡張を有効にする。`proofs/` は拡張なしのままで、遅いカーネルでの再検査も変わらない。

## 2. 証明したこと

検査は GitHub Actions のワークフロー `antt` で行う。実行 [53046123008](https://github.com/tk42/uar/actions/runs/53046123008) で、`refine/` の 428 宣言がすべて受理された。同じ実行で `proofs/` の 1576 宣言も受理されている。

| モジュール | 内容 | 宣言 |
| --- | --- | --- |
| `Numbers.antt` | `unary` と、数の判定と演算の一致 | 9 |
| `Kernel.antt` | 状態(`CState`)、設定(`Config`)、観測イベント(`CObs`)、enqueue(§4.1)、deliver(§4.2)、endGeneration(§4.3)、halt(§4.7) | 34 |
| `Sim.antt` | 番号付け `Frame`、状態の対応 `Sim`、実行キューについての補題 | 36 |
| `Deliver.antt` | deliver が `Sim` を保ち、同じ答えを返すこと | 7 |
| `Halt.antt` | endGeneration と halt が `Sim` を保ち、同じ観測イベントを出すこと | 9 |
| `Ops.antt` | ホスト操作の結果(`CResult`)、advance、inject、drain、shutdown | 13 |
| `Host.antt` | 4つのホスト操作が `Sim` を保ち、同じ答えと同じ観測イベントを出すこと | 21 |
| `Watch.antt` | 木の形と上限(`Shape`)、watch slot の書き込み、notify(§4.4) | 9 |
| `Notify.antt` | notify が `Sim` を保ち、同じ観測イベントを出すこと | 14 |
| `Restart.antt` | startWorker、startSubtree(§4.5)と、その部品(新しい世代の slot、`c_covers`、`c_raise`) | 10 |
| `Started.antt` | startWorker と startSubtree が `Sim` を保ち、同じ観測イベントを出すこと | 15 |
| `Policy.antt` | 方針関数(`c_recent`、`c_policy`)、decision、start_node、再起動の試み(do_restart) | 6 |
| `Decision.antt` | 方針と decision が同じ答えを出すこと、再起動の試みが `Sim` を保つこと | 10 |
| `Escalate.antt` | kill_subtree、climb(escalate)、decide、terminate | 11 |
| `Decide.antt` | escalate、decide、terminate が `Sim` を保ち、同じ観測イベントを出すこと | 14 |
| `Tick.antt` | tick の入力の答え(`CInternal`)、TickBegin、CtxSend、CtxEmit、TickEnd(§5.1〜§5.3)、入力ごとの振り分け(`c_step`)、キューの先頭を選ぶ `c_first` | 32 |
| `TickBegin.antt` | 答えの対応(`TSim`)、TickBegin が `Sim` を保ち、同じ答えと同じ観測イベントを出すこと | 31 |
| `TickCtx.antt` | CtxSend と CtxEmit について同じこと | 6 |
| `TickEnd.antt` | TickEnd と、tick の入力のどれについても同じこと(`step-sim`) | 17 |
| `Actors.antt` | アクターの呼び出し(`CCall`)とアクター(`CActors`)、TickBegin の答えから続く入力の列、入力の列の実行(`c_run`)、ホストから見た tick(`c_tick`) | 13 |
| `HostTick.antt` | アクターの対応(`ActSim`)、入力の列の対応、ホストから見た tick が `Sim` を保ち、同じ答えと同じ観測イベントを出すこと | 19 |
| `Operate.antt` | ホスト操作(`COp`)、1つの操作(`c_operate`、`c_perform`)、操作の列(`c_play`)とその答えの列(`c_answers`) | 6 |
| `Play.antt` | 両側の操作の組(`Twin`)、操作の列が `Sim` を保ち、ホストへの答えの列が同じであること | 13 |
| `Reached.antt` | Kernel の側の上限(`KBounds`)、モデルの到達可能な状態についての定理を Kernel の到達する状態に移したもの(`reached-bounds`) | 14 |
| `Declared.antt` | 数で宣言した木(`Decl`)とその検査(`d_valid`)、そこから作る仕様(`spec_of`)、番号付け(`frame_of`)、整形式性(`wf_of`)、Kernel の初期状態(`c_init`)とモデルの初期状態との対応(`init-sim`)、宣言した木での一致と上限(`declared-play`、`declared-bounds`) | 73 |
| `Scenarios.antt` | 設計書の試験のうち Supervisor が関わらないもの(T-01〜T-03、T-10、T-11、T-16、T-17、T-19)を、Kernel の計算として確かめたもの | 51 |
| `Supervised.antt` | 設計書の試験のうち監視と watch のもの(T-04〜T-09、T-13〜T-15、T-18)を、同じ形で確かめたもの | 42 |
| `Sample.antt` | モデルの例の木に番号を付けたものと、その上の deliver、halt、ホスト操作、notify、startSubtree、terminate、TickBegin、TickEnd、ホストから見た tick、操作の列の評価、例の木で到達する状態の上限、例の木を数で宣言したもの | 64 |

**状態の対応。** `Sim c σ` は、Kernel の状態 `c` がモデルの状態 `σ` を表すことを言う。

- `σ` の数(時刻、通し番号、世代、Mailbox の中の通し番号、再起動の履歴の時刻)は、`c` の数を `unary` で写したものである。
- `σ` のワーカー `w` の状態は、`c` の列 `workers` の位置 `ix w` にある。Supervisor `t` の状態は、列 `sups` の位置 `sx t` にある。どちらの位置も列の長さより小さい。`workers` の長さは、ワーカーの数である。
- `σ` の実行キューの各ワーカーを位置に写すと、`c` の実行キューになる。実行中のワーカーも同じである。
- フェーズと Outbox は同じである。

観測イベントの列は、モデルの列の各イベントを Kernel の形に写したもの(ワーカーと Supervisor を位置に、数をネイティブな数に)と等しい、という形で対応させる。

**番号付けの仮定。** 定理は、モデルの `Spec` と、その番号付け `Frame` を引数に取る。`Frame` は次を仮定する。

- ワーカーに位置を与える関数 `ix` と、Supervisor に位置を与える関数 `sx` が単射であること。
- ワーカーの位置が宣言の順に 0 から並ぶこと。正確には、宣言の逆順に読んだ位置の列が、ワーカーの数から 1 ずつ減る列であること(`order`)。halt はワーカーを宣言の逆順に終了させ、Kernel は位置を上から数え下ろすので、これが要る。
- runtime 識別子に数を与える関数 `rx` が単射で、自分の識別子が設定の値に写ること。
- Mailbox の容量、通し番号の上限、時刻の上限が、設定の値を `unary` で写したものであること。
- 各ワーカーが watch するワーカーの位置の列が、木の形(`Shape`)の `watches` にあること。世代の上限が `Shape` の `gen_max` を `unary` で写したものであること。各ワーカーの親の位置が `Shape` の `parents` に、各 Supervisor の祖先の位置の列が `ancestors` にあること。各ワーカーと各 Supervisor の再起動の方針(`worker_modes`、`sup_modes`)と、各 Supervisor の再起動予算(`max_restarts` と `windows`。数は `unary` で写す)が `Shape` にあること。

**watch slot。** watcher の slot は、ワーカー1つにつき1つの項目を持つ列で、ワーカー `x` の項目は位置 `ix x` にある。watch していないワーカーの項目は空のままである。`SlotSim` は、モデルの slot の関数が、各 `x` でこの列の項目を写したものに等しく、列の長さがワーカーの数であることを言う。メモリはワーカー1つにつきワーカーの数に比例する。静的な木の参照プロファイル(v0.1)では、これで足りると判断した。

`Shape` は出力の上限(`k_out`)も持ち、`Frame` はそれがモデルの上限を `unary` で写したものであることも仮定する。

ワーカーの型を特定の型に固定していないので、番号を付けられる `Spec` なら何にでも使える。

**定理。**

    deliver-sim : (d : DestOf S) (m : S.Msg) (c : KS S) (σ : State S)
        → Sim S F c σ
        → Agree (c_deliver F.cfg (dest_down S F d) m c) (deliver S d m σ)

    ended-sim : (w : S.Worker) (r : Reason S.Code) (ca : KA S) (a : Acc S)
        → ASim S F ca a
        → ASim S F (c_end_generation (F.ix w) r ca) (end_generation S w r a)

    halt-sim : (sr : StopReason) (ca : KA S) (a : Acc S)
        → ASim S F ca a
        → ASim S F (c_halt sr ca) (halt S sr a)

    advance-sim : (dt : ℕ) (c : KS S) (σ : State S)
        → Sim S F c σ
        → RSim (c_advance F.cfg dt c) (host S (advance_in (unary dt)) σ)

    inject-sim : (r : S.Rid) (w : S.Worker) (m : S.Msg) (hm : S.accepts w m ≡ true)
        (c : KS S) (σ : State S)
        → Sim S F c σ
        → RSim (c_inject F.cfg (F.rx r) (F.ix w) m c) (host S (inject_in r w m hm) σ)

    drain-sim : (c : KS S) (σ : State S) → Sim S F c σ → RSim (c_drain c) (host S drain_in σ)

    shutdown-sim : (c : KS S) (σ : State S) → Sim S F c σ → RSim (c_shutdown c) (host S shutdown_in σ)

    tick-begin-sim : (cp : List ℕ → Option ℕ) (pick : Pick S) (hp : PickSim S F cp pick)
        (c : KS S) (σ : State S)
        → Sim S F c σ
        → TSim S F (c_tick_begin F.shape cp c) (tick_begin S pick σ)

    ctx-send-sim : (d : DestOf S) (m : S.Msg) (c : KS S) (σ : State S)
        → Sim S F c σ
        → TSim S F (c_ctx_send F.cfg (dest_down S F d) m c) (ctx_send S d m σ)

    ctx-emit-sim : (o : S.Out) (c : KS S) (σ : State S)
        → Sim S F c σ
        → TSim S F (c_ctx_emit F.shape o c) (ctx_emit S o σ)

    tick-end-sim : (r : StepResult S.St S.Code) (c : KS S) (σ : State S)
        → Sim S F c σ
        → TSim S F (c_tick_end F.cfg F.shape r c) (tick_end S r σ)

    step-sim : (cp : List ℕ → Option ℕ) (pick : Pick S) (hp : PickSim S F cp pick)
        (i : StepInput S) (c : KS S) (σ : State S)
        → Sim S F c σ
        → TSim S F (c_step F.cfg F.shape cp (input_down S F i) c) (step S pick i σ)

    tick-sim : (cp : List ℕ → Option ℕ) (pick : Pick S) (hp : PickSim S F cp pick)
        (ca : CActors S.Msg S.Out S.St S.Code) (act : Actors S) (hs : ActSim S F ca act)
        (c : KS S) (σ : State S)
        → Sim S F c σ
        → RSim S F (c_tick F.cfg F.shape cp ca c)
            (record {
              state = (perform S pick (op_tick act) (fresh S σ)).st;
              out = answer S pick (op_tick act) σ;
              obs = (perform S pick (op_tick act) (fresh S σ)).log
            })

    play-sim : (cp : List ℕ → Option ℕ) (pick : Pick S) (hp : PickSim S F cp pick)
        (ts : List (Twin S F)) (ca : KA S) (a : Acc S)
        → ASim S F ca a
        → ASim S F (c_play F.cfg F.shape cp (kernel_ops S F ts) ca) (play S pick (model_ops S F ts) a)

    answers-sim : (cp : List ℕ → Option ℕ) (pick : Pick S) (hp : PickSim S F cp pick)
        (ts : List (Twin S F)) (ca : KA S) (a : Acc S)
        → ASim S F ca a
        → answers S pick (model_ops S F ts) a ≡ c_answers F.cfg F.shape cp (kernel_ops S F ts) ca

    reached-bounds : (cp : List ℕ → Option ℕ) (pick : Pick S) (hp : PickSim S F cp pick)
        (c0 : KS S)
        → Sim S F c0 (init S)
        → (ts : List (Twin S F))
        → KBounds F.cfg F.shape (c_play F.cfg F.shape cp (kernel_ops S F ts) (c_fresh c0)).st

    -- Declared.antt。d は数で宣言した木、ok はそれが検査を通るという証明
    init-sim : Sim (spec_of d) (frame_of d ok) (c_init d) (init (spec_of d))

    declared-bounds : (ts : List (Twin (spec_of d) (frame_of d ok)))
        → KBounds d.cfg d.shape
            (c_play d.cfg d.shape c_first (kernel_ops (spec_of d) (frame_of d ok) ts) (c_fresh (c_init d))).st

`Agree p q` は、2つの結果の状態がまた `Sim` で対応し、2つの返り値(`Accepted`、`Full` など)が等しいことである。`ASim` は、状態が `Sim` で対応し、そこまでの観測イベントの列が対応することである。`RSim` は、ホスト操作の結果について、状態が `Sim` で対応し、答え(`adv_ok`、`injected accepted`、`drained_out` の列など)が等しく、観測イベントの列が対応することである。つまり、対応する状態から同じ手続きを行うと、対応する状態に移り、同じ答えを返し、同じ観測イベントを出す。

`TSim` は、tick の入力の結果について、状態が `Sim` で対応し、答え(`StartInit`、`StartStep`、`SendResult`、`Done` など)がモデルの答えを Kernel の形に写したもの(ワーカーを位置に、世代と通し番号をネイティブな数に)に等しく、観測イベントの列が対応することである。次に動かすワーカーは、モデルでは実行キューから選ぶ関数 `pick` が決める。Kernel では位置の列から選ぶ関数 `cp` が決め、`PickSim` は、どのキューでも `cp` が `pick` の選んだワーカーの位置を選ぶことを言う。キューの先頭を選ぶもの(`c_first` と `first_of`)はこれを満たす(`first-pick`)。

tick の入力の証明は、deliver、endGeneration、halt、terminate の定理を使う。TickBegin では、Mailbox の先頭と slot のうち通し番号が最小のものを選ぶ処理が両側で同じ事象を選ぶこと、TickEnd では、まだ取るものがあるかの判定が両側で同じになることを示した。CtxEmit は、モデルが持つ出力の記録(`emitted`)を Kernel は持たない。`Sim` はこの列を対応させていない。

**ホストから見た tick。** モデルでは、tick はアクターの振る舞い(`Actors`)を引数に取る。TickBegin を行い、その答えに応じて、init ならその終わり方を、ステップなら呼び出し(送信と出力)の列と終わり方を入力の列にし、TickEnd まで順に行う。答えは、停止していれば `tick_stopped`、init かステップを行ったなら `tick_progress`、どちらも無ければ `tick_idle` である。Kernel の側のアクター(`CActors`)は、ワーカーを位置で、世代と事象を Kernel の形で受け取る。`ActSim` は、どのワーカー、世代、事象についても、2つのアクターが同じ終わり方と、Kernel の形に写せば同じ呼び出しの列を返すことを言う。定理はこれを仮定に取る。証明は、入力の列が両側で対応することを示し、入力を1つずつ `step-sim` で進める。

**操作の列。** `Twin` は、1つの操作を両側の組として与える。tick なら2つのアクターと、それらが同じことをするという証明(`ActSim`)を持つ。ほかのホスト操作は、モデルの入力から番号付けで Kernel の操作を作る。`play-sim` と `answers-sim` は、対応する状態から同じ操作の列を行うと、対応する状態に移り、ホストへの答えの列が同じになることを言う。`first-sim` と合わせると、例の木では、初期状態からのどの操作の列でも Kernel がモデルと同じことをする。

**Kernel が到達する状態。** `KBounds` は、Kernel の状態について次を言う。通し番号が上限以下、時刻が上限以下、どのワーカーの世代も上限以下(`gens_le`。Rattle の側の `requires` と同じ形)、Outbox の長さが上限以下、ステップの外である(`running` が無い)、Stopping でない。`reached-bounds` は、モデルの整形式性(`WellFormed`)を仮定し、初期状態を表す Kernel の状態から、どの操作の列を行っても `KBounds` が成り立つことを言う。証明は、`play-sim` で両側を対応させ、モデルの `reachable-bounds`(I-1、I-11)と `reachable-rest`(操作の後は落ち着いている)を `Sim` で写す。世代については、位置が数より小さければそれがあるワーカーの位置であること(`onto`。`Frame` の `order` から)を使う。例の木では、これがどの操作の列についても成り立つ(`sample-reached`)。

**宣言した木。** `Decl` は、Kernel が読む形で木を宣言する。中身は次のとおりである。

- 設定(`Config`)と形(`Shape`)
- ワーカーの数と Supervisor の数
- root の位置(Supervisor の数より小さいという証明つき)
- 各位置のワーカーが受け付けるメッセージ

`spec_of` は、宣言からモデルの仕様を作る。ワーカーは、ワーカーの数より小さい位置(`Fin`)である。Supervisor も同じように位置で表す。`workers` は位置を 0 から並べた列である。各ワーカーの親、各 Supervisor の祖先、watch する相手は、`Shape` の表から引く。

検査 `d_valid` は、真偽値の計算で次の3つを確かめる。

- watch する相手が、すべてワーカーの位置である。
- 親と祖先が、すべて Supervisor の位置である。
- 各 Supervisor の祖先の列は、空か、「親と、その親の祖先の列」である。

検査を通る宣言について、`frame_of` は番号付けを作り、`wf_of` はモデルの整形式性を示す。番号付けでは、位置をそのまま番号にする。どのワーカーも `workers` にちょうど1回現れることは、位置の列の中でその位置を数えて示した。

`c_init` は Kernel の初期状態である。どのワーカーも created で、実行キューは位置の順に並び、どの Supervisor も稼働中である。`init-sim` は、これがモデルの初期状態を表すことを言う。したがって、`play-sim` と `reached-bounds` は検査を通るどの宣言にも当てはまる(`declared-play`、`declared-bounds`)。

表が短くて値を引けないときは、既定の値を使う。親は root、方針は temporary、数は 0 である。方針や上限の表の長さは検査していない。

ホスト操作の証明は、deliver と halt の定理を使い、ほかには、ステップの途中かどうか(`running`)とフェーズの判定が両側で同じになることと、時刻の加算と減算の変換(`Numbers.antt`)だけを使う。drain は、モデルが持つ取り出し済みの列(`drained`)を Kernel は持たない。`Sim` はこの列を対応させていないので、Kernel は取り出したものを捨ててよい。

**空虚でないことの確認。**

- `Sample.antt` で、モデルの例(`proofs/src/Uar/Example.antt` の、Supervisor 1つとワーカー2つの木)に番号を付け、`Frame` の仮定をすべて満たした。初期状態どうしが `Sim` で対応することも示した(`first-sim`)。定理の仮定は満たせる。
- 同じモジュールで、Kernel の手続きを具体的な状態で評価した。どれも `refl` で通る。
  - deliver。`wa` へ `ping` を送ると、返り値は `Accepted`、メッセージは通し番号 0 で位置 0 の Mailbox に入り、次の通し番号は 1 になり、実行キューは変わらない。
  - halt。初期状態で行うと、観測イベントは「位置 1 のワーカーの終了、位置 0 のワーカーの終了、runtime の停止」の順になり、フェーズは Stopped、Supervisor は稼働していない状態になる。
  - 操作の列。2回の tick と drain を初期状態から行うと、答えの列は `tick_progress`、`tick_progress`、`drained_out []` になる。1回目の tick で位置 0、2回目で位置 1 のワーカーが init を行う。一致の定理を例に当てはめたもの(`sample-play-agrees`、`sample-answers-agree`)も通る。
  - ホストから見た tick。init では状態 0 で成功し、ステップでは何も呼ばずに状態を保つアクター(`quiet`)で初期状態を tick すると、観測イベントは「位置 0 のワーカーが世代 0 で init を始めた、init が成功して終わった」の2つになり、答えは `tick_progress` になる。一致の定理を例に当てはめたもの(`sample-tick-agrees`)も通る。
  - 宣言した木。例の木を数で宣言したもの(`decl`)は、検査を通る(`decl-valid`)。その初期状態は、手で書いた初期状態に等しい(`decl-first`)。どちらも `refl` で通る。`declared-bounds` を `decl` に当てはめたもの(`sample-declared`)も通る。
  - tick。初期状態でキューの先頭を選んで TickBegin を行うと、位置 0 のワーカーが世代 0 で init を始め(`c_start_init 0 0`)、キューは位置 1 だけになる。続けて init が成功して TickEnd を行うと、位置 0 のワーカーは Ready になり、取るものが無いのでキューに戻らない。どちらの一致の定理も例に当てはめて通る(`sample-begin-agrees`、`sample-end-agrees`)。
- Kernel の定義を1か所ずつ誤らせた98通りを、すべて拒否した(`tests/negative/antt/refine.mutants`)。どれも、名指しした証明の中で拒否されている。
  - deliver(11通り): 通し番号を進めない、容量を1つ多く見る、メッセージに次の番号を付ける、隣の位置に書く、created のワーカーをキューに入れる、キューに二重に入れる、Pid の世代を見ない、Addr 宛てに Gone を返す、停止後に受理する、別の runtime 宛てを配送する、満杯なのに受理する。
  - endGeneration と halt(7通り): 終了したワーカーをキューに残す、終了の観測イベントに次の世代を書く、生存していないワーカーを終了させる、ワーカーを宣言の順に終了させる、Supervisor を稼働中のままにする、キューを空にしない、停止の観測イベントを出さない。
  - ホスト操作(8通り): advance が時刻の上限を今の時刻から数えない、advance が時刻を進めない、停止後の advance に `adv_ok` を返す、inject が宛先の番号を取り違える、inject が Stopping のまま停止しない、drain が Outbox を空にしない、停止後の shutdown に `host_invalid` を返す、shutdown が別の停止理由で止める。
  - notify(8通り): 新しい項目で通し番号を進めない、Ready の watcher を起こさない、古い項目に新しい番号を付ける、古い項目の世代を書き換えない、watcher 自身の項目を読む、隣の項目に書く、watch しているかを watcher でなく相手の位置で読む、位置を後ろから回る。
  - startWorker と startSubtree(9通り): 世代を進めない、世代の上限を1つ多く見る、新しい世代をキューに入れない、古い世代を観測イベントに書く、新しい世代に slot の列を作らない、`covers` が祖先を見ない、Supervisor の位置を数え違える、`sup_restarted` を出さない、部分木の外のワーカーも起動する。
  - 方針と再起動の試み(5通り): 窓の外の試みも数える、予算の内外を取り違える、ワーカーに Supervisor の方針を使う、別の Supervisor の履歴を読む、試みを履歴に書かない。
  - decide、escalate、terminate(9通り): 止めた Supervisor の履歴を消さない、部分木の Supervisor を止めない、終了したワーカーの watcher に知らせない、生存していないワーカーも終了させる、root で runtime を止めない、escalate の理由を取り違える、decided を出さない、ワーカーが自分の位置で decide する、terminate が watcher に知らせない。
  - tick(19通り): TickBegin がワーカーをキューに残す、init の答えに別の世代を書く、取った slot を空にしない、取ったメッセージを Mailbox に残す、slot を通し番号の大きい順に選ぶ、Mailbox の先頭と slot の比べ方を逆にする、停止後も TickBegin でワーカーを選ぶ、キューの先頭を選ばない、ステップの外でも送信を受け付ける、CtxEmit が Outbox の上限を見ない、CtxEmit が出力を Outbox に入れない、Stopping 中の TickEnd でもキューに入れる、slot だけが残っているときに取るものが無いとする、StopSelf でワーカーを終了させない、Stopping 中の init の結果で停止する、Stopping 中のステップの結果で停止しない、Stopping 中に init の結果を受け付ける、TickEnd が実行中のワーカーを消さない、TickEnd が `step_ended` を出さない。
  - ホストから見た tick(7通り): init の終わり方を入力にしない、ステップの呼び出しを入力にしない、入力の観測イベントを捨てる、入力の列を1つ目で止める、停止したのに `tick_progress` を返す、ステップを行ったことを数えない、TickBegin を入力の列に入れない。
  - 操作の列(4通り): 操作の観測イベントを捨てる、操作を飛ばす、答えを最初の状態から計算し続ける、drain で shutdown を行う。
  - 宣言した木(9通り): 祖先の列の検査を外す、親の検査を外す、watch する相手の検査を外す、空の列と空でない列を等しいとする、位置を逆の順に並べる、どの位置も数える、初期状態の Supervisor を止めておく、初期状態のワーカーを1つ多く作る、初期状態のキューを逆の順にする。
  - その他(2通り): `unary` が1つ数え落とす、例の2つのワーカーを同じ位置に置く。

- 同じモジュールで、ホスト操作を例の初期状態で評価した。inject は `injected accepted` を返す。advance で 3 進めると時刻は 3 になり、上限 20 を越えて 21 進めると `adv_stopped counter_exhausted` を返す。drain は空の列を返す。shutdown は「位置 1 のワーカーの終了、位置 0 のワーカーの終了、runtime の停止(host_shutdown)」を観測し、`shut_down host_shutdown` を返す。inject の一致の定理を例に当てはめたもの(`sample-inject-agrees`)も通る。

**設計書の試験。** 設計書 §13 の試験のうち、T-12 を除く T-01〜T-19 を、Kernel の計算として書いた(`Scenarios.antt`、`Supervised.antt`)。

- 形はどれも同じである。試験ごとにアクターを書き、初期状態(`c_start`)からホスト操作の列を行う。そして、ホストへの答えの列、観測イベントの列(またはその一部)、ワーカーの状態を、期待する値と比べる。
- どれも `refl` で通る。
- Kernel はモデルと同じことをする(`play-sim`)ので、これはモデルの振る舞いでもある。
- 一致の定理は、Kernel がモデルに従うことを言う。この試験は、モデル自体が設計書の意図どおりに振る舞うことを、具体的な入力で確かめる。
- 期待する値は、設計書の記述から手で導いて書いた。T-08、T-09、T-18 の3つは、最初に書いた値が計算と合わなかった。調べると、どれも値を導くときの誤りで、Kernel とモデルの誤りではなかった。
  - T-08：上限を越えた時点で、失敗したワーカーはもう終わっているので、部分木の停止で kill されるのはもう一方のワーカーだけである。
  - T-09 と T-18：世代の数え方を1つ誤っていた。

  直した値で通った。ほかの試験は、最初に書いた値で通った。

| 試験 | 定理 | 確かめたこと |
| --- | --- | --- |
| T-01 | `t01-order`、`t01-told` | 2つのワーカーが互いに送り合うと、init の後、ステップが交互に並ぶ。送るものが無くなると tick は Idle を返す |
| T-02 | `t02-told` | 1つのワーカーから別のワーカーへの3回の送信が、送った順に1回ずつ届く(drain で確かめる) |
| T-03 | `t03-told`、`t03-kept` | 容量 2 の Mailbox への3件目が Full で戻る。先の2件は順に残る |
| T-10 | `t10-told`、`t10-log`、`t10-none` | 通し番号の上限で inject が runtime を CounterExhausted で止め、以後の tick と inject は Stopped を返す。全世代が後ろから終わり、戻らない |
| T-11 | `t01-log` | Kernel は操作の列の関数なので、同じ列からは同じ状態、答え、観測イベントが出る。T-01 の観測イベントの列を値として書いた |
| T-16 | `t16-told`、`t16-none` | shutdown の後、tick は Stopped、inject はメッセージを返し、drain は使える。世代は残らない |
| T-17 | `t17-sends`、`t17-end`、`t17-told` | ステップの中で通し番号が尽きると、その送信と以後の送信は Stopped で戻る。ステップが返った後に runtime は CounterExhausted で止まる |
| T-19 | `t19-emits`、`t19-told` | Outbox の上限を越えた出力は Full で戻る。ステップが失敗して再起動されても、受理済みの出力は drain で emit の順に出る |
| T-04 | `t04-told`、`t04-kinds`、`t04-same` | 失敗したワーカーを watch するワーカーは、その Down を1回受け取る。その世代と状態は変わらない |
| T-05 | `t05-told`、`t05-gen`、`t05-sends` | 再起動で世代が変わる。古い Pid への送信は Gone、Addr への送信は新しい世代に届く |
| T-06 | `t06-kinds` | Mailbox が満杯の watcher への Down は slot に残り、通し番号の順にメッセージの後で届く |
| T-07 | `t07-kinds` | watcher が受け取る前に2回終わると、Down は1回だけ届く。世代は最後に終わったもの、通し番号は最初の終わりのものである |
| T-08 | `t08-ends` | 上限 2 の Supervisor は2回再起動し、3回目の要求で終わる。配下は kill され、親が部分木ごと再起動する |
| T-09 | `t09-gens` | その後、どちらのワーカーも新しい世代である |
| T-13 | `t13-kinds` | 送信の直後に失敗したワーカーからは、メッセージ、Down の順に届く |
| T-14 | `t14-ends`、`t14-dropped` | init が毎回失敗するワーカーは、受理済みのメッセージを捨てて2回再起動され、3回目でエスカレーションする |
| T-15 | `t15-told`、`t15-ends` | transient の正常終了と temporary の失敗は再起動されない。Addr への inject は NotRunning を返す |
| T-18 | `t18-history`、`t18-ends` | 親が部分木を再起動すると、その Supervisor の履歴は空に戻り、同じ時間窓の中でまた2回再起動できる |

T-12(停止しないステップを持つアクターは、検証済みのビルドで拒否される)は Rattle の側の試験で、ここには無い。

**遅いカーネルでの再検査。** 同じ実行で、`deliver-sim`、`halt-sim`、`advance-sim`、`inject-sim`、`drain-sim`、`shutdown-sim`、`notify-sim`、`start-sim`、`subtree-sim`、`restart-sim`、`decide-sim`、`terminate-sim`、`first-sim`、`sample-agrees`、`sample-inject-agrees`、`sample-notify-agrees`、`sample-subtree-agrees`、`sample-terminate-agrees`、`tick-begin-sim`、`ctx-send-sim`、`ctx-emit-sim`、`tick-end-sim`、`step-sim`、`run-sim`、`tick-sim`、`play-sim`、`answers-sim`、`sample-begin-agrees`、`sample-end-agrees`、`sample-tick-agrees`、`sample-play-agrees`、`sample-answers-agree`、`reached-bounds`、`sample-reached`、`wf_of`、`init-sim`、`declared-play`、`declared-bounds`、`decl-valid`、`decl-first`、`sample-declared`、`t01-log`、`t17-sends`、`t19-told`、`t07-kinds`、`t18-ends` を遅いカーネルで再検査した。46個とも通った。公理は使っていない。`proofs/` の定理と違い、ネイティブコードの答えに依存する。`deliver-sim` は 1506 項目に依存し、そのうち 160 項目がネイティブコードの答えを使っている。`halt-sim` は 1468 項目に依存し、そのうち 135 項目である。ホスト操作では、`inject-sim` が最も多く、1708 項目に依存し、そのうち 194 項目である。tick の入力では `step-sim` が 2356 項目に依存し、そのうち 419 項目である。ホストから見た tick の `tick-sim` は 2529 項目に依存し、そのうち 438 項目である。操作の列の `answers-sim` は 2661 項目に依存し、そのうち 471 項目である。宣言した木の `declared-bounds` は 3803 項目に依存し、そのうち 619 項目である。

### 2.1 Rattle の側: deliver

`runtime/kernel/`(Rattle のクレート `uar_kernel`)に deliver を書いた。VM `rattle-build` の上流のワークスペースでビルドし、契約の証明まで通った(`Checking the theorem`、`Checking the typing`)。

**`refine/` を Rattle の論理に取り込む。** モデル(`proofs/src`)と `refine/src` を、それぞれ AnTT のライブラリ(`runtime/logic/model`、`runtime/logic/refine`)にし、`rattle_logic` で論理に加えた(`runtime/logic/BUILD.bazel`)。`refine/` の `nat` 拡張はそのまま受け入れられた。上流の論理のライブラリも同じ拡張を使っている。Bazel の側のプロジェクトファイルは、mount の相対パスだけが `refine/antt-project.json` と違う。`src/` は `spike/rattle/vm.sh sync` が写す。`main` の `312d4ff` の `refine/`(`Ops.antt`、`Host.antt` を含む)で論理を作り直しても通った。

**状態の型。** Rattle の構造体と enum に `impl Model` を付け、契約からは `refine/` の型に見えるようにした。`Kernel` は `CState ℕ ℕ ℕ ℕ`、`Worker` は `CWorker`、`Life` は `CLife`、`Slot` は `CSlot`、`Config` は `Config`、`Dest` は `CDest` である。`Phase`、`Stage`、`Reason`、`StopReason` はモデルの型(`uar.Uar.Types`)に、`SendResult` は `uar.Uar.Io` の型に見える。メッセージ、出力、アクターの状態、失敗の理由のコードは、どれも `u64` に固定した(§2.7 で、失敗の理由のコードのほかはジェネリックにした)。`Vec<T>` は列に見え、`Vec` の要素の書き換えは `native.List.set` で述べられる(上流の `LendsAt`)。これは `refine/` が使う `set` と同じである。

**契約。**

    pub fn deliver(&mut self, cfg: &Config, d: Dest, m: u64) -> SendResult
        requires { self.old.seq ≤ cfg.now.seq_max }
        ensures { (self.new, result) ≡ specs.c_deliver cfg.now d m self.old }

`requires` は、通し番号に 1 を足すときに桁があふれないために要る。モデルでは不変条件だが、`Config` を `Kernel` の外に置いたので、構造体の不変条件にできない。外すと、ゴール `overflow_add-seq` が残って拒否される。

**証明。** `refine/` の手続きは `unfoldable` で、既定のタクティクには中身が見えない。最初のビルドでは、deliver の9つの分岐の `returns` がすべて残った。`refine/` は変えずに、`runtime/kernel/proofs/` に次の補題を書き、`proofs/Lib.antt` でタクティクの規則(`ruleset default_tactic`)に加えた。分岐ごとの答えは書いていない。

- 定義の式(18個)。`c_deliver`、`c_deliver_phase`(フェーズごと)、`c_deliver_life`(生存の有無ごと)、`c_deliver_live`、`c_miss`、`c_gen_ok`、`c_wake`(段階ごと)、`c_enqueue`、`c_has`。どれも `unfolding` と `refl` の1行である。
- 列の補題(5個)。Rattle の `get` が述べる `get_elem?` と `refine/` が読む `get_or` をつなぐもの(`get_or-at`。範囲の外は上流の `get_or-eq_default`)と、`Vec::contains` が述べる `HasAny` と `c_has` をつなぐもの(`has-true`、`has-false` と、その2つが使う `any-has`、`has-any`)。帰納法で、合わせて約30行である。

`proofs/` は補題23個、合わせて約145行(注釈と空行を除く)である。大半は式の補題の型で、証明の本体は、帰納法の5個を除けば1行ずつである。実装(`src/lib.rt`)は約260行で、大半は型と `impl Model` である。

**否定的な確認。** 実装、契約から見た値、規則を1か所ずつ誤らせた15通りを、すべて拒否した(`runtime/negative/mutants.sh`、`refused 15, accepted 0`、7分3秒)。どれも、誤らせた分岐のゴールで拒否されている。

- deliver(12通り): 別の runtime 宛てを配送する、Stopping のまま受理する、Pid の世代を見ない、容量を1つ多く見る、通し番号が上限でも停止しない、メッセージに次の番号を付ける、隣の位置に書く、通し番号を進めない、created のワーカーをキューに入れる、キューに二重に入れる、Addr 宛てに Gone を返す、`requires` を外す。
- 契約から見た値(2通り): `Stopped` を `full` と見る、`Pid` の位置と世代を入れ替えて見る。
- 規則(1通り): `has-true` と `has-false` を規則から外す。

**ビルドの時間**(2 vCPU)。AnTT 本体と Rattle のツールチェーンは Phase 0 でビルド済みである。`refine/` を変えた後のビルド(論理の検査を含む)は約39秒、クレートだけを変えた後は 15〜35 秒だった。

**ほかの手続きへの見通し(deliver を書いた時点のもの。§2.2 で確かめた)。** 定義の式を規則に加える方法は、そのまま使える。endGeneration は、式の補題に加えて、`c_remove`(キューから取り除く)と Rattle の側の取り除き方をつなぐ補題が要る。halt はワーカーの列と Supervisor の列を回るので、Rattle の側にループが入る。ループには不変条件と測度を `proofs/Invariants.antt` に手で書く(上流の文書)。その不変条件は「位置 k より上のワーカーは終了させた」を `c_end_down` で述べる形になる見込みで、deliver より手で書く量が多い。どちらも観測イベントの列(`CAcc` の `log`)を持つので、`CObs` を表す Rattle の enum も要る。これは見込みであり、まだ書いていない。

### 2.2 Rattle の側: endGeneration、halt、ホスト操作

`runtime/kernel/src/lib.rt` に、endGeneration、halt と、tick を除くホスト操作の4つを足した。VM でビルドし、契約の証明まで通った。`refine/` は変えていない。

**型。** 観測イベント(`Obs`、`CObs ℕ`)、状態と観測イベントの組(`Acc`、`CAcc`)、ホスト操作の答え(`HostOut`、モデルの `HostOut ℕ ℕ`)、ホスト操作の結果(`Outcome`、`CResult`)を足した。`Obs` が持つのは、いまの手続きが出す2つ(ワーカーの世代の終了と runtime の停止)だけである。ほかの観測イベントは、それを出す手続きを書くときに足す。

**契約。** どれも「Rattle の結果が `refine/` の手続きの値と等しい」という形である。endGeneration と halt は `Acc` を書き換え、ホスト操作は `Kernel` を受け取って `Outcome` を返す。

    impl Acc {
        pub fn end_generation(&mut self, w: usize, r: Reason)
            ensures { self.new ≡ specs.c_end_generation w r self.old }
        pub fn halt(&mut self, r: StopReason)
            ensures { self.new ≡ specs.c_halt r self.old }
    }
    impl Kernel {
        pub fn advance(self, cfg: &Config, dt: u64) -> Outcome
            ensures { result ≡ specs.c_advance cfg.now dt self }
        pub fn inject(self, cfg: &Config, r: u64, w: usize, m: u64) -> Outcome
            requires { self.seq ≤ cfg.now.seq_max }
            ensures { result ≡ specs.c_inject cfg.now r w m self }
        pub fn drain(self) -> Outcome
            ensures { result ≡ specs.c_drain self }
        pub fn shutdown(self) -> Outcome
            ensures { result ≡ specs.c_shutdown self }
    }

内部の関数(`remove`、`end_if_live`、`end_down`、`stop`、`halt_if_stopping`、`downs`、`fresh`、`idle`、`adv_result`、`shut_result`)も、それぞれ `refine/` の同名の手続き(`c_` 付き)に対する契約を持つ。

**`requires`。** 足したのは inject の1つだけで、deliver と同じ「通し番号が上限を越えていない」である。inject は deliver を呼ぶので要る。外すと、deliver を呼ぶところのゴール(`deliver-sent-requires`)が残る。これはモデルの不変条件 I-1 から出る(`proofs/src/Uar/Bounds.antt` の `seq_le`)。advance は時刻の上限についての `requires` を要しなかった。残りの時間(`time_max - now`、上限を越えていれば 0)と `dt` を比べてから足すので、あふれないことを既定のタクティクが示した。`Config` は `Kernel` の外のままにした。

**証明。** 手で答えたゴールはない。deliver と同じく、`refine/` の手続きの定義の式を補題にしてタクティクの規則に加え、残りは既定のタクティクが解いた。

- 定義の式(31個)。`c_end_generation`、`c_end_if_live`、`c_is_live`(生存の有無ごと)、`c_end_down`(0 と、0 より大きいとき)、`c_stop`、`c_halt`、`c_halt_if_stopping`(フェーズごと)、`c_fresh`、`c_idle`、`c_adv_result`、`c_shut_result`、`c_adv_out` と `c_shut_out`(フェーズごと)、`c_injected`、`c_advance`、`c_inject`、`c_drain`、`c_shutdown`、モデルの `is_none` と `is_stopped`(場合ごと)。`c_end_down` の0より大きいときの式は、`suc j - 1` を `j` にするのに `omega` を1回使う。ほかは `unfolding` と `refl` の1行である。
- 列の補題(6個)。末尾に1つ足した列から取り除く式(`remove-snoc`、帰納法)と、それと上流の `take-suc` から、読んだところを1つ進めたときの式(`remove-take`)。`c_remove w []`。`replicate` に末尾から1つ足す式(`replicate-snoc`、帰納法)。`c_downs l` が `length l` 個の `c_sdead` の列であること(`downs-replicate`、帰納法)。これで `c_stop` の式を `replicate` で書いた。上流の `set_of_length-le`(範囲の外への書き込みは列を変えない)と `take_of_length-le` も規則に加えた。
- **ループの不変条件**(`proofs/Invariants.antt`、2つ)。実行キューから取り除くループ(`remove`)は「`kept` は、読んだところまでの列から `w` を取り除いたもの」と「読んだ位置は列の長さ以下」。稼働していない Supervisor を作るループ(`downs`)は「作った列は `count` 個の `c_sdead`」と「`count ≤ n`」。どちらのループも入力を変えないので、不変条件は今の値と入力だけで書ける。測度は、残りの長さである。
- **halt は再帰にした。** 後ろのワーカーから順に終える部分(`end_down`)は、`refine/` の `c_end_down` と同じ形の再帰である(`k` が0なら何もせず、そうでなければ位置 `k - 1` を終えてから `k - 1` で自分を呼ぶ)。契約は `self.new ≡ specs.c_end_down k r self.old` で、不変条件は要らない。再帰の大きさは `k` である(`impl-Acc-end_down-size`)。深さはワーカーの数になる。

`proofs/` は全体で補題60個になった(`Equations.antt` 約430行、`Invariants.antt` 約30行。どちらも注釈と空行を含む)。実装(`src/lib.rt`)は約580行になった。

**否定的な確認。** 新しい手続きを1か所ずつ誤らせた21通りを足し、すべて拒否された。どれも、誤らせた手続きのゴールで拒否されている。全体では36通りになり、すべて拒否された(`refused 36, accepted 0`。全体の実行に13分15秒)。全体の実行で、deliver のときの1通り(`rules-without-membership`)の書き換えが、今回の規則の行の変更で何も変えなくなっていたので、式を今の行に合わせて直し、拒否されることを確かめた。

- endGeneration(7通り): 実行キューから取り除かない、世代を終えない、観測イベントの世代を0にする、取り除くループが何も取り除かない、ループの不変条件から「読んだところまで」を外す、生存していないワーカーも終える、`remove-take` を規則から外す。
- halt(6通り): 位置0のワーカーだけを繰り返し終える、`normal` を理由にする、Supervisor をそのままにする、実行キューを空にしない、停止の観測イベントを出さない、作った Supervisor を稼働中にする。
- ホスト操作(8通り): advance が上限ちょうどで停止する、advance が時刻を進めない、停止後の advance に `adv_ok` を返す、inject が Stopping のまま停止しない、inject の `requires` を外す、drain が空の列を渡す、shutdown が別の理由で止める、停止後の shutdown に `host_invalid` を返す。

**ビルドの時間**(2 vCPU)。`refine/` を変えた後(#37 に rebase した後)のビルドは 40.7 秒、クレートだけを変えた後は約18秒だった。

### 2.3 Rattle の側: notify、startWorker、startSubtree、decide、escalate、terminate

`runtime/kernel/src/lib.rt` に、Core Semantics §4.4〜§4.7 の手続きの残りを足した。VM でビルドし、契約の証明まで通った。`refine/` と `proofs/` は変えていない。

**型。** ツリーの形(`Shape`。watch の表、世代の上限、親、祖先、ワーカーと Supervisor の再起動の方針、再起動の回数の上限と時間の窓、`refine/` の `Shape`)、再起動の方針(`Mode`)、終わり方の分類(`Class`)、判断(`Decision`)、ワーカーか Supervisor か(`Node`、`CNode`)を足した。`Mode`、`Class`、`Decision` はモデルの型(`uar.Uar.Types`)に見える。`Obs` には、いまの手続きが出す4つ(判断、Supervisor の終了、ワーカーの再起動、Supervisor の再起動)を足し、6つになった。tick が出す観測イベントは、まだ無い。

**契約。** どれも「Rattle の結果が `refine/` の手続きの値と等しい」という形である。

    impl Acc {
        pub fn notify(&mut self, cfg: &Config, sh: &Shape, x: usize, g: u64, r: Reason)
            requires { self.old.st.seq ≤ cfg.now.seq_max }
            ensures { self.new ≡ specs.c_notify cfg.now sh.now x g r self.old }
        pub fn start_worker(&mut self, sh: &Shape, x: usize)
            requires { specs.gens_le sh.now.gen_max (specs.gens self.old.st.workers) ≡ true }
            ensures { self.new ≡ specs.c_start_worker sh.now x self.old }
        pub fn start_subtree(&mut self, sh: &Shape, s: usize)
            requires { specs.gens_le sh.now.gen_max (specs.gens self.old.st.workers) ≡ true }
            ensures { self.new ≡ specs.c_start_subtree sh.now s self.old }
        pub fn escalate(&mut self, cfg: &Config, sh: &Shape, s: usize)
            requires seq { self.old.st.seq ≤ cfg.now.seq_max }
            requires bounded { specs.gens_le sh.now.gen_max (specs.gens self.old.st.workers) ≡ true }
            ensures { self.new ≡ specs.c_climb cfg.now sh.now s (specs.get_or sh.now.ancestors s []) self.old }
        pub fn decide(&mut self, cfg: &Config, sh: &Shape, s: usize, c: Node, r: Reason)
            requires seq { … }  requires bounded { … }
            ensures { self.new ≡ specs.c_decide cfg.now sh.now s c r self.old }
        pub fn terminate(&mut self, cfg: &Config, sh: &Shape, w: usize, r: Reason)
            requires seq { … }  requires bounded { … }
            ensures { self.new ≡ specs.c_terminate cfg.now sh.now w r self.old }
    }

escalate の契約が `c_climb` を使うのは、`refine/` が escalate(s) を「`s` の祖先の列を `c_climb` で上る」と書いていて、`c_escalate` という名前の関数を持たないからである。`c_decide` も同じ式で escalate を呼ぶ。内部の関数(`notify_slot`、`notify_one`、`notify_up`、`empties`、`covers`、`below`、`raise`、`start_below`、`classify`、`wants`、`recent`、`policy`、`node_mode`、`decision`、`start_node`、`do_restart`、`lower`、`live_below`、`end_list`、`notify_all`、`kill_with`、`kill_subtree`、`climb` など)も、それぞれ `refine/` の対応する手続きに対する契約を持つ。

**`requires`。** 2種類で、どちらもモデルの不変条件 I-1 から出る(`proofs/src/Uar/Bounds.antt`)。

- 通し番号が上限を越えていない(`seq ≤ seq_max`、`seq_le`)。deliver、inject と同じもので、notify が新しい項目に番号を付けるときに要る。notify と、notify を呼ぶ手続き(`kill_with`、`kill_subtree`、`climb`、escalate、decide、terminate)が持つ。notify の後も上限を越えないことを `ensures` に書き、続けて呼ぶ手続きがそれを使う。terminate からこの `requires` を外すと、notify を呼ぶところのゴールが残って拒否される。
- どのワーカーの世代も上限 `gen_max` 以下である(`gen_le`)。startWorker は世代が上限に等しければ停止し、そうでなければ 1 を足す。上限以下であれば、足しても桁があふれない。これを列の上の述語で書いた(`specs/Lib.antt` の `gens` と `gens_le`。ワーカーの列から世代の列を取り、どれも上限以下かを見る)。startWorker と、それを呼ぶ手続き(`start_below`、startSubtree、`start_node`、`do_restart`、`climb`、escalate、decide、terminate)が持つ。startWorker の後もそれが成り立つことを `ensures` に書いた。世代を変えない手続き(notify、`end_if_live`、`end_down`、halt、`end_list` など)は、世代の列を変えないことを `ensures` に書いた。startWorker からこの `requires` を外すと拒否される。最初は、書き換えるワーカー1つの世代についての `requires` も書いていたが、外しても受理された(否定的な確認で分かった)。タクティクは列の述語から補題 `bounded-at` でそれを出すので、外した。

**証明。** 手で答えたゴールはない。§2.1、§2.2 と同じく、`refine/` の手続きの定義の式を補題にしてタクティクの規則に加え、残りは既定のタクティクが解いた。補題は `runtime/kernel/proofs/Supervision.antt`(78個、約670行。注釈と空行を除くと約565行)に書いた。

- 定義の式。notify(`c_notify`、`c_notify_each`、`c_notify_one`、`c_notify_slot`、`c_notify_life`、`c_with_slot`、`c_put_slot`)、startWorker と startSubtree(`c_start_worker`、`c_start_subtree`、`c_start_below`、`c_raise`、`c_empties`、`c_unless_stopped`、`c_say_sup_restarted`)、方針(`classify` と `wants` を場合ごと、`c_recent`、`c_policy`、`c_node_mode`、`c_decision`、`c_start_node`、`c_do_restart`、`choose`)、escalate と terminate(`c_lower`、`c_live_below`、`c_end_list`、`c_notify_all`、`c_kill_with`、`c_kill_subtree`、`c_say_sup_exited`、`c_say_decided`、`c_climb`、`c_decide`、`c_terminate`)。
- **列を回る手続き。** `refine/` は、列を前から(`upto k`)または後ろから(`countdown k`)回る形と、列の位置 `i` から後ろ(`drop i l`)を回る形で書いてある。Rattle の側は、前者を `k` についての再帰(`notify_up`、`start_below`、`live_below`)に、後者を `i` についての再帰(`end_list`、`notify_all`、`climb`)にした。前者には、末尾に1つ足した列の式を帰納法で示した(`notify_up-pred`、`start_below-pred`、`live_below-pred`)。後者には、`drop i l` を `l` の `i` 番目と `drop (i + 1) l` に分ける式(`drop-next`)を使った。Supervisor の列を書き換える `raise` と `lower` は、`Vec::pop` で最後の要素を取り、残りで自分を呼び、`push` で戻す再帰にした。`pop` の結果を `take` と最後の要素に分ける式(`split-last`)と、`c_raise_from` と `c_lower_from` に末尾を1つ足したときの式を、帰納法で示した。
- **再帰の大きさ**(`proofs/Invariants.antt`、8つ)。`k` についての再帰は `k`、`i` についての再帰は残りの長さ、`raise` と `lower` は Supervisor の列の長さである。
- **ループの不変条件**(2つ)。空の slot の列を作るループ(`empties`)は §2.2 の `downs` と同じ形である。再起動の時刻の履歴から窓の中のものを残すループ(`recent`)は「残したものは、読んだところまでの列に `c_recent` を当てたもの」と「読んだ位置は列の長さ以下」である。
- **世代の上限。** 世代の列についての補題(4個)。世代を変えない書き換えは世代の列を変えないこと(`gens-keep`)、列の述語から位置1つの世代の上限を出すこと(`bounded-at`)、世代が上限より小さい位置に 1 を足しても列の述語が保たれること(`bounded-next`)など。

`proofs/` は全体で補題が138個になった。実装(`src/lib.rt`)は約1250行になった。

**否定的な確認。** 新しい手続きを1か所ずつ誤らせた30通りを足し、すべて拒否された。最初の実行では、startWorker の、書き換えるワーカー1つの世代についての `requires` を外す1通りが受理された。その `requires` を契約から外し、この1通りを残りの `requires` を外すものに直して、拒否されることを確かめた(上の **`requires`**)。全体では66通りになり、すべて拒否された(`refused 66, accepted 0`。全体の実行に52分8秒)。

- notify(5通り): 新しい項目に番号を付けた後に通し番号を進めない、watcher を起こさない、新しい項目を書かない、watch の表を相手の位置で引く、watcher に2回知らせる。
- startWorker と startSubtree(9通り): 世代を進めない、世代の上限を見ない、実行キューに入れない、`requires` を外す、Supervisor を稼働中にしない、Supervisor の再起動の観測イベントを出さない、`raise` が稼働中にしない、祖先を見ない、部分木の外のワーカーも起動する。
- 方針と decide(5通り): 窓の外の再起動も数える、回数の上限を1つ多く見る、ワーカーの方針を Supervisor の表から引く、判断の観測イベントを出さない、再起動の時刻を履歴に残さない。
- escalate(5通り): Supervisor を止めない、watcher に知らせない、生存していないワーカーも終える、根で上限に達しても停止しない、判断の理由を `shutdown` にする。
- terminate(3通り): watcher に知らせない、自分の位置で判断を求める、通し番号の `requires` を外す。
- 契約から見た値、不変条件、規則(3通り): 再起動の観測イベントの位置と世代を入れ替えて見る、`recent` の不変条件から「読んだところまで」を外す、`bounded-next` を規則から外す。

**ビルドの時間**(2 vCPU)。クレートと `proofs/` を変えた後のビルドは 44〜50 秒だった。`refine/` は変えていない。

### 2.4 Rattle の側: tick の入力

`runtime/kernel/src/lib.rt` に、tick の入力の4つ(TickBegin、CtxSend、CtxEmit、TickEnd。Core Semantics §5.1〜§5.3)と、それを振り分ける手続き(`refine/` の `c_step`)を足した。VM でビルドし、契約の証明まで通った。`refine/` と `proofs/` は変えていない。

**型。** 事象(`Event`、`CEvent`)、CtxEmit の答え(`EmitResult`)、アクターの振る舞いの結果(`StepResult`)、入力の答え(`Internal`、`CInternal`)、入力の結果(`Step`、`CStep`。状態、答え、観測イベントの列)、入力(`Input`、`CStepInput`)、Ready のワーカーが次に取る事象(`Next`、`CNext`)を足した。`EmitResult` と `StepResult` はモデルの型(`uar.Uar.Io`)に見える。`Obs` には、ステップの始まりと終わりの2つを足し、8つになった。始めた事象の種類(`Kind`、`CKind`)と終わり方(`Ended`、モデルの `Outcome`)も足した。

**契約。** どれも「Rattle の結果が `refine/` の手続きの値と等しい」という形である。入力は `Kernel` を受け取って `Step` を返す。次に動かすワーカーは実行キューの先頭で、`refine/` の `c_first` を渡す。

    impl Kernel {
        pub fn tick_begin(self, sh: &Shape) -> Step
            ensures { result ≡ specs.c_tick_begin sh.now specs.c_first self }
        pub fn ctx_send(self, cfg: &Config, d: Dest, m: u64) -> Step
            requires seq { self.seq ≤ cfg.now.seq_max }
            ensures { result ≡ specs.c_ctx_send cfg.now d m self }
        pub fn ctx_emit(self, sh: &Shape, o: u64) -> Step
            ensures { result ≡ specs.c_ctx_emit sh.now o self }
        pub fn tick_end(self, cfg: &Config, sh: &Shape, r: StepResult) -> Step
            requires seq { self.seq ≤ cfg.now.seq_max }
            requires bounded { specs.gens_le sh.now.gen_max (specs.gens self.workers) ≡ true }
            ensures { result ≡ specs.c_tick_end cfg.now sh.now r self }
        pub fn step(self, cfg: &Config, sh: &Shape, i: Input) -> Step
            requires seq { … }  requires bounded { … }
            ensures { result ≡ specs.c_step cfg.now sh.now specs.c_first i self }
    }

内部の関数(`sidle`、`better`、`least_from`、`least_slot`、`next_event`、`in_step`、`begin_life`、`allowed`、`outcome`、`has_pending`、`settle`、`end_active`、`end_stopping`、`end_phase` など)も、それぞれ `refine/` の対応する手続きに対する契約を持つ。

**`requires`。** 新しい種類はない。CtxSend は deliver を呼ぶので、deliver と同じ通し番号の `requires` を持つ。TickEnd は、Active のときに terminate を呼ぶので、terminate と同じ2つ(通し番号と世代の上限)を持つ。振り分ける手続き(`step`)は、その両方を持つ。どれもモデルの不変条件 I-1 から出る(§2.3)。TickBegin と CtxEmit は `requires` を持たない。

**証明。** 手で答えたゴールはない。§2.1〜§2.3 と同じく、`refine/` の手続きの定義の式を補題にしてタクティクの規則に加えた。補題は `runtime/kernel/proofs/Ticks.antt`(90個、約690行。注釈と空行を除くと約590行)に書いた。

- 定義の式。TickBegin(`c_better`、`c_least_slot`、`c_next_event`、`c_begin_slot`、`c_begin_ready`、`c_begin_life`、`c_begin_pick`、`c_tick_begin`、`c_first`)、CtxSend と CtxEmit(`c_is_running`、`c_in_step_of`、`c_ctx_send`、`c_ctx_emit`、モデルの `is_running_stage`)、TickEnd(`c_has_pending`、`c_settle_life`、`c_settle`、`c_end_active`、`c_end_stopping`、`c_end_phase`、`c_allowed`、`c_allowed_life`、`c_tick_end_at`、`c_tick_end_of`、`c_tick_end`、モデルの `fits`、`fits_step`、`is_init_result`、`is_step_result`、`outcome`)、`c_step`。どれも場合ごとに1つで、`unfolding` と `refl` の1行か、場合を分けて `grind` で閉じる2行である。
- **列の先頭。** Mailbox と実行キューの先頭を読む式は、Rattle の `get(0)` が述べる `get_elem?` の形にした(`first-is`、`next_event-*`、`has_pending-*`)。Mailbox の先頭を除くのには `Vec::remove(0)` を使った。その結果(`take 0 l ++ drop 1 l`)が `tail l` であることの補題と、空の列の `tail` は空であることの補題も最初は書いたが、規則から外しても受理された(否定的な確認で分かった)。既定のタクティクが上流の定義から示すので、2つとも外した。
- **再帰の大きさ**(`proofs/Invariants.antt`、1つ)。watch する位置の列から最小の slot を探す部分(`least_from`)は、§2.3 の `drop i` の形の再帰で、大きさは残りの長さである。ループは新しく入っていない。
- 最初のビルドで残ったゴールは1つだった。TickEnd で状態を続ける部分(`settle`)で、生存していないワーカーにも `get_mut` で書き戻していた。`refine/` の `c_settle_life` は、その場合に状態をそのまま返す。生存していないワーカーには触れずに戻るように実装を直すと、通った。

`proofs/` は全体で補題が228個になった。実装(`src/lib.rt`)は約1840行になった。

**否定的な確認。** tick の入力を1か所ずつ誤らせた21通りを足し、すべて拒否された。最初の実行では、`remove-head` を規則から外す1通りが受理された。その補題と `tail-empty` を外し(上の **列の先頭**)、この1通りを `first-is` を外すものに直して、拒否されることを確かめた。全体では87通りになり、すべて拒否された(`refused 87, accepted 0`。全体の実行に1時間20分38秒)。

- TickBegin(6通り): 停止後も始める、実行キューの2番目を選ぶ、created のワーカーを running にする、Mailbox の先頭と slot の番号が等しいときに Mailbox を取る、取った slot を空にしない、観測イベントにメッセージを番号として書く。
- CtxSend と CtxEmit(6通り): ステップの外の送信を受け付ける、送信の答えを `done` にする、CtxSend の `requires` を外す、ステップの外の出力を受け付ける、出力の上限を1つ多く見る、出力を Outbox に入れない。
- TickEnd(6通り): 実行中のワーカーを消さない、initializing のワーカーにステップの結果を許す、Active で next を返したワーカーを実行キューに戻さない、stop_self を `shutdown` で終える、観測イベントで stop_self を next と書く、TickEnd の世代の上限の `requires` を外す。
- 振り分け(1通り): TickBegin を何もしない入力にする。
- 契約から見た値と規則(2通り): ステップの始まりの観測イベントの位置と世代を入れ替えて見る、`first-is` を規則から外す。

**ビルドの時間**(2 vCPU)。クレートと `proofs/` を変えた後のビルドは 48〜59 秒だった。`refine/` は変えていない。

### 2.5 Rattle の側: ホストから見た tick と、ホスト操作の列

`runtime/kernel/src/lib.rt` に、ホストから見た tick(Core Semantics §3.3、`refine/` の `c_tick`)と、ホスト操作を1つ行う手続き(`c_operate`、`c_perform`)と、ホスト操作の列(`c_play`、`c_answers`)を足した。VM でビルドし、契約の証明まで通った。`refine/` と `proofs/` は変えていない。

**アクターの渡し方。** tick はアクターを呼ぶ。実際の系では、アクターはアプリケーションが書くコードで、検証済みのコアの外にある。Rattle で書ける形を3つ比べた。

- (a) trait の実装として渡す。trait `Actors` は ghost のメンバー `actors` を持ち、契約からは、実装の値が `refine/` のアクター(`CActors ℕ ℕ ℕ ℕ`)に見える。2つのメソッド `on_init` と `on_step` は、そのフィールドと等しい答えを返すことを契約に持つ。Kernel の手続きは `A: Actors` についてジェネリックに書く。上流の文書によれば、trait は ghost のメンバーを持て、各実装がそれを定義する(上流の `docs/REFERENCE.md`「Invariants and models」と、例の `tests/programs/impl_trait/cards`)。ジェネリックな関数は、境界を満たすどの型についても1度だけ証明され(`docs/GUIDE.md`「Monomorphization is optional」)、その契約は、呼ぶ trait のメソッドが契約を守ることを仮定する(`docs/GUIDE.md`「Contracts」)。Phase 0 の項目4(`spike/rattle/kernel`)でも、同じ形でアクターの step を呼んだ。
- (b) アクターの答えをデータとして渡す。tick を「TickBegin」と「答えを受け取って続ける」の2つの呼び出しに分けることになる。モデルの tick はホスト操作1つなので、契約を `c_tick` に対して述べるには、返した答えから定数のアクターを作ることになる。そうすると、Kernel がアクターに正しい引数(位置、世代、状態、事象)を渡したことを、契約は何も言わない。
- (c) 外部の Rust の関数として呼ぶ(ADR-028 の `axioms`)。外部関数の契約は公理になる。その契約が「答えは `CActors` のフィールドと等しい」と言うには、AnTT の具体的な関数を名指す必要がある。クレートは自分の公理を宣言できず(`docs/GUIDE.md`「Axioms」)、「何かの関数である」とだけ言う公理は書けない。名指した関数は、Rust のコードがその関数を計算するという主張になる。

(a) を採った。公理を使わず、契約は「結果は `c_tick` の値と等しい」のまま、アクターについては「メソッドがメンバーと一致する」ことだけを仮定する。これは、`CActors` が抽象しているものと同じである。Kernel の証明はどの実装についても成り立ち、実装の側は、自分のメソッドがメンバーと一致することを自分のクレートで証明する。ADR-028 との関係では、駆動の周期を持つ main は Rattle で書き、外部の Rust は入出力の狭い境界の後ろに置く。アクターは Rattle のコードで(設計書 §6.6 の検証の範囲の表で `#[total]` を検査する部分)、main はその値を tick に渡す。アクターの計算を外部の Rust に置く場合は、実装のメソッドがそれを呼び、その公理はアプリケーションのクレートに入る。Kernel の証明は変わらない。

例のアクター `Quiet`(`refine/` の `Sample.antt` の `c_quiet`。init は状態 0 で成功し、ステップは何も呼ばずに状態を保つ)を `lib.rt` に書いた。実装がメンバーと一致することは、そこで証明される。trait の契約が満たせることの確認でもある。

**操作の表し方。** Rattle の操作 `Op`(`Tick`、`Advance`、`Inject`、`Drain`、`Shutdown`)の tick はアクターを持たない。契約からは、`Op` はアクターを受け取って `refine/` の操作(`COp`)になる関数に見える(`Tick` は `λ act. c_op_tick act`)。列を行う手続きは、1つのアクターの値を受け取り、`specs/Lib.antt` の `with_actors`(列の各要素にアクターを渡す)で、どの tick にも同じアクターを渡す。モデルの操作の列は tick ごとに別のアクターを許すが、アプリケーションのアクターは1つなので、その特別な場合を契約にした。tick ごとにアクターを持つ `Op<A>` にすると、契約から見た値が `A` のメンバーを引くことになり、上流では `#[keyed_by]` が要る(`tests/prover/given/packed`)。そこまでは要らないと判断した。

**型。** アクターの呼び出し(`Call`、`CCall`)、init とステップの終わり方(`InitAnswer`、`StepAnswer`。モデルの `uar.Uar.Host` の型)、trait `Actors`、操作(`Op`)を足した。

**契約。** どれも「Rattle の結果が `refine/` の手続きの値と等しい」という形である。次に動かすワーカーは実行キューの先頭で、`refine/` の `c_first` を渡す。`A-Actors.actors act.now` は、契約から見たアクターである。

    pub trait Actors {
        ghost actors: { Self → specs.CActors ℕ ℕ ℕ ℕ };
        fn on_init(&self, w: usize, g: u64) -> InitAnswer
            ensures { result ≡ (actors self.now).on_init w g };
        fn on_step(&self, w: usize, st: u64, e: Event) -> (Vec<Call>, StepAnswer)
            ensures { result ≡ (actors self.now).on_step w st e };
    }
    impl Kernel {
        pub fn tick<A: Actors>(self, cfg: &Config, sh: &Shape, act: &A) -> Outcome
            requires seq { self.seq ≤ cfg.now.seq_max }
            requires bounded { specs.gens_le sh.now.gen_max (specs.gens self.workers) ≡ true }
            ensures { result ≡ specs.c_tick cfg.now sh.now specs.c_first (A-Actors.actors act.now) self }
        pub fn operate<A: Actors>(self, cfg: &Config, sh: &Shape, act: &A, op: Op) -> Outcome
            requires seq { … }  requires bounded { … }
            ensures { result ≡ specs.c_operate cfg.now sh.now specs.c_first (op (A-Actors.actors act.now)) self }
    }
    impl Acc {
        pub fn perform<A: Actors>(self, cfg: &Config, sh: &Shape, act: &A, op: Op) -> (Acc, HostOut)
            requires seq { self.st.seq ≤ cfg.now.seq_max }  requires bounded { … }
            ensures {
                result ≡ (specs.c_perform cfg.now sh.now specs.c_first (op (A-Actors.actors act.now)) self,
                          (specs.c_operate cfg.now sh.now specs.c_first (op (A-Actors.actors act.now)) self.st).out)
            }
        pub fn play<A: Actors>(self, cfg: &Config, sh: &Shape, act: &A, ops: &Vec<Op>) -> (Acc, Vec<HostOut>)
            requires seq { … }  requires bounded { … }
            ensures {
                result ≡ (specs.c_play cfg.now sh.now specs.c_first (specs.with_actors (A-Actors.actors act.now) ops.now) self,
                          specs.c_answers cfg.now sh.now specs.c_first (specs.with_actors (A-Actors.actors act.now) ops.now) self)
            }
    }

内部の関数も、それぞれ `refine/` の対応する手続きに対する契約を持つ。入力を1つ行って観測イベントを足す `apply`(`c_apply`)、呼び出しの列を `i` 番目から入力にして TickEnd まで行う `run_body`(`c_run` と `c_body`)、TickBegin の答えに応じてアクターを呼ぶ `reply`(`c_run` と `c_reply`)、`init_result`、`step_result`、`call_input`、`begins`、`tick_out`、操作の列を `i` 番目から行う `play_from`(`c_play` と `c_answers`)である。tick の、TickBegin とそれに続く入力の列(`c_tick_inputs`)は、`tick` が TickBegin を行い、`reply` が残りを行う形で実装した。

**`requires`。** 新しい種類はない。tick と、操作を行う手続き(`operate`、`perform`、`play`)と、入力を行う内部の関数(`apply`、`run_body`、`reply`)は、TickEnd と同じ2つ(通し番号が上限を越えていない、どのワーカーの世代も上限以下である)を持つ。どちらもモデルの不変条件 I-1 から出る(`proofs/src/Uar/Bounds.antt` の `seq_le` と `gen_le`。§2.3)。Kernel が到達するどの状態でもこの2つが成り立つことは、`refine/` の `reached-bounds`(`Reached.antt`)が示している。tick は CtxSend(deliver を呼ぶ)と TickEnd(terminate を呼ぶ)を行い、操作の列は tick と inject を行うので、要る。

**上限が保たれること。** tick は入力を続けて行い、操作の列は操作を続けて行う。次の入力と次の操作の `requires` を示すため、入力と操作の後も2つの上限が成り立つことを、`ensures` に書き足した。足したのは、deliver、CtxSend、CtxEmit、TickBegin、TickEnd、`step`、4つのホスト操作、terminate とそれが呼ぶ手続き(decide、escalate、`climb`、`do_restart`、`start_node`、startWorker、`start_below`、startSubtree)、TickBegin と TickEnd の部品(`begin_life`、`settle`、`end_active`、`end_stopping`、`end_phase`)、`end_generation`、`halt_if_stopping` である。通し番号を変えない手続きは「変えない」と、変えうる手続きは「上限以下」と書いた。世代の列を変えない手続きは「変えない」と、変えうる手続き(startWorker を呼ぶもの)は「上限以下」と書いた。`requires` は増えていない。

**証明。** 手で答えたゴールはない。§2.1〜§2.4 と同じく、`refine/` の手続きの定義の式を補題にしてタクティクの規則に加えた。補題は `runtime/kernel/proofs/Operate.antt`(47個、約350行)に書いた。

- 定義の式。`c_init_result`、`c_step_result`、`c_call_input`、`c_body`、`c_reply`、`c_begins`(答えごと)、`c_tick_out`(フェーズごと)、`c_apply`、`c_run`、`c_tick_inputs`、`c_tick`、`c_after`、`c_operate`(操作ごと)、`c_play`、`c_answers`、`with_actors`。
- **tick を Acc の上で行うこと。** `c_perform` は tick を、それまでの観測イベントを持つ Acc の上で入力の列として行い、`c_operate` は新しい Acc(`c_fresh`)の上で行う。両者が「状態から操作を行い、答えの観測イベントを足す」(`c_after`)に等しいことを示した(`perform-after`)。tick の場合は、入力の列を行うと、それまでの観測イベントの後ろに列の観測イベントが続くという補題(`run-shift`、入力の列についての帰納法)から出る。`perform-after` を規則にし、Rattle の `perform` は `operate` の結果を足す形にした。
- **世代の列。** 最初のビルドで、deliver、`end_generation`、`settle` の「世代の列を変えない」が残った。どれも、`get_mut` で借りたワーカーの中身(Mailbox、段階、生存)を書き換える。ワーカーの世代が元の世代と等しいなら、`set` で書き換えても世代の列は変わらないという補題(`gens-set`)を規則に加えると、通った。
- **再帰の大きさ**(`proofs/Invariants.antt`、2つ)。`run_body` と `play_from` は、§2.3 の `drop i` の形の再帰で、大きさは残りの長さである。ループは新しく入っていない。
- 式を規則に加えた最初のビルドで、それまで通っていた `climb` の `returns` が残った。要らなかった式 `[] ++ l ≡ l` を規則から外すと、通った(同じビルドで再帰の大きさも足したので、原因は切り分けていない)。規則を増やすと、ほかの手続きのゴールの探索が変わりうる。

`proofs/` は全体で補題が275個になった。実装(`src/lib.rt`)は約2210行になった。

**否定的な確認。** 新しい手続きと、足した `ensures` を1か所ずつ誤らせた30通りを足し、すべて拒否された(`refused 30, accepted 0`。30通りの実行に31分50秒)。どれも、誤らせた手続きか、それを呼ぶ手続きのゴールで拒否されている。全体では117通りになり、すべて拒否された(`refused 117, accepted 0`。全体の実行に2時間8分8秒)。

- ホストから見た tick(14通り): 入力の観測イベントを捨てる、呼び出しの列の終わりで TickEnd を行わない、呼び出しを1つ飛ばす、送信を出力にする、init に世代 0 を渡す、ステップに状態 0 を渡す、init の失敗をステップの失敗にする、ステップの stop を失敗にする、ステップを始めたことを数えない、停止したのに `tick_progress` を返す、何も行わなかったのに `tick_progress` を返す、TickBegin の観測イベントを捨てる、tick の世代の上限の `requires` を外す、`apply` の通し番号の `requires` を外す。
- 操作の列(6通り): drain で shutdown を行う、inject で宛先の位置を 0 にする、操作の観測イベントを捨てる、答えを記録しない、操作を1つ飛ばす、2番目の操作から始める。
- アクター、契約から見た値、規則(5通り): trait の `on_step` の契約を外す、`Quiet` の init がメンバーと違う状態を返す、`Inject` の runtime とアドレスを入れ替えて見る、`perform-after` を規則から外す、`gens-set` を規則から外す。
- 上限が保たれること(5通り): deliver から「世代の列を変えない」を外す、terminate から「通し番号が上限以下」を外す、startWorker から「通し番号を変えない」を外す、TickBegin から「世代の列を変えない」を外す、`step` から「世代が上限以下」を外す。どれも、それを使う手続き(inject、`end_active`、`start_below`、`step`、`apply`)のゴールで拒否された。足した `ensures` が、続く入力と操作の `requires` を示すのに使われていることの確認である。

**ビルドの時間**(2 vCPU)。クレートと `proofs/` を変えた後のビルドは約60秒(59.7秒)だった。`main` の `refine/`(`Declared.antt`、`Reached.antt` を含む)に rebase した後、論理の作り直しを含むビルドは 112.9 秒で通った。`refine/` は変えていない。否定的な確認は rebase の前に行った。

### 2.6 Rattle の側: 最初の状態と、停止しないアクター(T-12)

`runtime/kernel/src/lib.rt` に、Kernel の最初の状態を作る関数と、最初の状態から操作の列を行う関数を足した。VM でビルドし、契約の証明まで通った。`refine/` と `proofs/` は変えていない。

**最初の状態。** `refine/` の `c_start n m`(`Declared.antt`)は、ワーカー `n` 個と Supervisor `m` 個の Kernel の最初の状態である。フェーズは Active、時刻と通し番号は 0 で、どのワーカーも世代 0 の created(Mailbox は空、slot は空の項目が `n` 個)、どの Supervisor も稼働中(履歴は空)、実行キューは位置の順(`upto n`)、実行中のワーカーは無く、Outbox は空である。宣言した木の初期状態 `c_init d` は `c_start d.count d.nsups` で、それがモデルの初期状態を表すことは `init-sim` が示している(§2)。

    impl Kernel {
        pub fn start(cfg: &Config, sh: &Shape, n: usize, m: usize) -> Kernel
            ensures { result ≡ specs.c_start n m }
            ensures seq { result.seq ≤ cfg.now.seq_max }
            ensures bounded { specs.gens_le sh.now.gen_max (specs.gens result.workers) ≡ true }
    }
    pub fn play_from_start<A: Actors>(cfg: &Config, sh: &Shape, act: &A, n: usize, m: usize, ops: &Vec<Op>)
        -> (Acc, Vec<HostOut>)
        ensures {
            result
            ≡ (specs.c_play cfg.now sh.now specs.c_first (specs.with_actors (A-Actors.actors act.now) ops.now)
                 (specs.c_fresh (specs.c_start n m)),
               specs.c_answers cfg.now sh.now specs.c_first (specs.with_actors (A-Actors.actors act.now) ops.now)
                 (specs.c_fresh (specs.c_start n m)))
        }
    pub fn play_quiet(cfg: &Config, sh: &Shape, n: usize, m: usize, ops: &Vec<Op>) -> (Acc, Vec<HostOut>)

`start` の本体は `cfg` と `sh` を使わない。後の2つの `ensures` が、操作に渡す上限を名指すためだけに受け取る。ワーカー、Supervisor、実行キューの列は、それぞれ末尾に1つずつ足すループで作る(`new_workers`、`new_sups`、`new_queue`。契約は `c_copies` と `upto` に対して述べる)。`play_quiet` は、例のアクター `Quiet`(§2.5)を `play_from_start` に渡す。契約は持たず、total であることだけが検査される(下の T-12)。

**`requires` を示すこと。** `play_from_start` は、`start` で最初の状態を作り、`fresh` で Acc にして、`play`(§2.5)を呼ぶ。`play` の2つの `requires`(通し番号が上限を越えていない、どのワーカーの世代も上限以下である)は、既定のタクティクが `start` の契約から示した。手で答えたゴールはない。`play` の中では、操作ごとの `ensures` がこの2つを保つ(§2.5)。したがって、Rattle の main は、最初の状態を作って操作を続けるとき、上限について何も示さなくてよい。

否定的な確認で分かったことがある。`start` の上限の `ensures` は、値の `ensures`(`result ≡ specs.c_start n m`)があれば要らなかった。どちらを外しても受理された。タクティクは `c_start` の値から、通し番号が 0 であることと、世代の列が 0 の列であること(下の `gens-replicate`、`zeros-le`)を出す。値の `ensures` も外すと、上限の `ensures` が `play` の `requires` を示すのに使われる(下の `first-only-seq`、`first-only-bounded`)。上限の `ensures` は、値を展開しなくても呼ぶ側が使える形として残した。

**証明。** 手で答えたゴールはない。補題は `runtime/kernel/proofs/Start.antt`(5個、約40行)に書き、タクティクの規則に加えた。

- `c_copies` を `replicate` にする式(`copies-replicate`)。`upto 0` の式と、1つ進んだ `upto` を末尾に1つ足した形にする式(`upto-zero`、`upto-snoc`)。
- 複製の世代の列は世代の複製であること(`gens-replicate`)と、0 の列はどの上限にも収まること(`zeros-le`)。
- **ループの不変条件**(`proofs/Invariants.antt`、3つ)。§2.2 の `downs` と同じ形で、「作った列は、数えた個数の複製(実行キューは `upto`)」と「数えた数は `n` 以下」である。測度は `n` との差である。
- 最初のビルドで残ったゴールは1つで、実行キューのループの初めの `[] ≡ upto 0` だった。`upto-zero` を規則に加えると通った。

`proofs/` は全体で補題が280個になった。実装(`src/lib.rt`)は約2300行になった。

**停止しないアクター(設計書 §12.1 の T-12)。** 上流の文書によれば、`#[total]` は「panic せず、終わる」ことである。クレートの `#![total]` はその既定を与え、`#[partial]` は関数ごとにそれを外す(`docs/REFERENCE.md`「Contracts」)。ジェネリックな関数の `#[total]` は、境界の trait のメソッドが終わり、panic しないことを仮定する(同じ節と、`compiler/proving/statements/README.md`「The spec that each word means」の `total_if (λ call _. bounds-end call)`)。ループと再帰には、`proofs/Invariants.antt` で測度(減っていく数)を与え、それが減ることを示す(`docs/GUIDE.md`)。したがって、Kernel の `tick`、`operate`、`play` は「アクターのメソッドが終わるなら、終わる」として証明されている。具体的なアクターを渡す total な関数が、そのアクターのメソッドが終わることを示す。

`play_quiet` がその関数である(クレートが `#![total]`)。`Quiet` のメソッドを停止しないものにした6通りは、すべて拒否された。

- `on_step` に終わらないループ(`while st == st {}`)を入れる。ループの不変条件と測度が無いので、`impl-Actors-for-Quiet-on_step` のゴール(`loop-st-init`、`loop-st-preserved`、`loop-st-smaller`、`returns`)が残る。
- 同じループに、不変条件(`st ≡ st`)と測度(`st`)を与える(`proofs/Invariants.antt` にも1つ足すミュータント)。残るゴールは `loop-st-smaller` だけで、その中身は「測度 < 同じ測度」である。ループは状態を変えないので、どの測度を与えても示せない。
- `on_step` が、`st` が 0 でなければ自分を呼ぶ。「`impl-Actors-for-Quiet-on_step` is recursive and has to end, so it needs a size」で拒否される。条件なしに自分を呼ぶ形は、証明の前にコンパイラが「this method always calls itself」で拒否したので、条件を付けた。
- `on_step` に `#[partial]` を付ける。本体は受理され、`play_quiet` でゴール `play_from_start-ends` と `play_from_start-allowed`(panic しないこと)が残る。検査器は「a generic function promises only what its bounds' methods do」と書く。
- `on_step` に `#[partial]` を付け、終わらないループも入れる。同じく `play_quiet` で拒否される。
- `on_init` に `#[partial]` を付ける。同じく `play_quiet` で拒否される。

**拒否されるものと、されないもの。** 拒否される場所は2つある。アクターのメソッドが total(クレートの既定か `#[total]`)なら、終わることを示せないループや再帰が、その本体で拒否される。メソッドが `#[partial]` なら、本体は受理され、そのアクターを Kernel に渡す total な関数で拒否される。どちらも無ければ受理される。`#[partial]` で終わらないループを持つ `on_step` は、`play_quiet` を除いた写しでは受理された(VM で1回だけ行った確認で、ミュータントには入れていない)。上流の文書によれば、total なコードは入出力をしない(戻ることを公理が述べる外部関数を除く)。入出力をする main は total にならない。したがって T-12 を検証済みビルドの性質にするには、次のどちらかが要る。

- アプリケーションのクレートを `#![total]` にして、アクターのメソッドに `#[partial]` を付けない。
- main から、アクターを Kernel に渡す total な関数(入出力をしない、1周期分の駆動)を呼ぶ。`play_quiet` がこの形である。

trait のメソッドに `spec` を書けば、すべての実装に停止を課せる(上流の `compiler/proving/statements/README.md`「A trait's methods」)。これは試していない。

**否定的な確認。** 最初の状態を誤らせた11通りと、上の T-12 の6通りを足し、すべて拒否された(`refused 17, accepted 0`)。`mutants.sh` には、2つのファイルを書き換えるミュータントのための関数(`mutant_two`)を足し、そのために既存の関数を部品に分けた。同じ実行で、既存の2通りが変わらず拒否されることも確かめた(19通りで約20分)。全体では134通りになった。134通りすべての実行はしていない。

- 最初の状態(11通り): 通し番号を 1 にする、実行キューを空にする、実行キューを逆の順にする、Supervisor を稼働していない状態で作る、Supervisor をワーカーの数だけ作る、世代を 1 にする、slot の列を作らない、値の `ensures` を外す、値の `ensures` と世代の上限の `ensures` を外す(`first-only-seq`)、値の `ensures` と通し番号の上限の `ensures` を外す(`first-only-bounded`)、`zeros-le` を規則から外す。`start` の `returns`、ループの `loop-count-preserved`(`new_workers`、`new_sups`、`new_queue`)、`play_from_start` の `returns` と `play-requires-clause-bounded`、`play-requires-clause-seq`、`start` の `returns-clause-bounded` で拒否された。
- 最初の実行では、上限の `ensures` を1つずつ外す2通りが受理された(上の **`requires` を示すこと**)。この2通りを、値の `ensures` も外すものに直した。また、新しいミュータントの名前が既存のもの(`start-forgets-seq`)と重なっていた。ミュータントは名前で選ぶので、新しいものは `first-` で始めた。

**ビルドの時間**(2 vCPU)。`main` の `refine/`(`c_start` を含む)で論理を作り直した最初のビルドは 119.4 秒だった(上のゴールが1つ残って失敗)。`upto-zero` を足した後のビルドは 45.4 秒、最後のビルドは 51.8 秒だった。`refine/` は変えていない。

### 2.7 Rattle の側: ジェネリックな Kernel

§2.1〜§2.6 では、メッセージ、出力、アクターの状態、失敗の理由のコードを、どれも `u64` に固定していた。`runtime/kernel/src/lib.rt` の Kernel を、メッセージの型 `M`、出力の型 `O`、アクターの状態の型 `S` についてジェネリックにした(設計書 §8.1)。失敗の理由のコードは `u64` のままである。VM でビルドし、契約の証明まで通った。`refine/` と、モデル(`proofs/`)は変えていない。`refine/` の手続きは、もともと `Msg Out St Code` についてジェネリックなので、契約はその型引数に Rattle の型引数を渡す形になった。

**型引数と境界。** 型は `Kernel<M, O, S>`、`Acc<M, O, S>`、`Outcome<M, O, S>`、`Step<M, O, S>`、`Internal<M, O, S>`、`Input<M, O, S>`、`Worker<M, S>`、`Life<M, S>`、`Stage<S>`、`SendResult<M>`、`HostOut<M, O>`、`Event<M>`、`EmitResult<O>`、`StepResult<S>`、`InitAnswer<S>`、`StepAnswer<S>`、`Call<M, O>`、`Op<M>` である。trait は `Actors<M, O, S>` にした(型引数で渡す。上流の文書は、関連型より型引数を勧めている。`docs/REFERENCE.md`「Other rules」)。Kernel の手続きの境界は `M: Drop, O: Drop, S: Drop` だけである。

- **`Drop` が要る理由。** 上流の Rattle では、`Drop` を持たない型は線形で、値を使い切らずにスコープから出すと拒否される。ジェネリックなコードが `T` を捨てるには `T: Drop` が要る(`docs/REFERENCE.md`「A type is linear unless it has `Drop`」)。Kernel はモデルどおりに値を捨てる。世代を終えるとき(endGeneration、halt)は Mailbox のメッセージと段階が持つ状態を捨て、入力の答え(`Internal`。受理されなかった送信のメッセージや出力を持つ)は tick の中で捨てる。`#[derive(Drop)]` も、各型引数に `Drop` を求める。
- **`Clone` と `Copy` は求めない。** メッセージと状態は、コピーせずに動かした(下の **動かし方**)。
- **アプリケーションへの帰結。** メッセージ、出力、状態の型は、`#[derive(Drop)]` を持つ enum や構造体でよく、`Vec` を持ってよい。コピーできなくてよい。線形な型(`Drop` を持たないもの)は使えない。クレートが `#![total]` なので、ジェネリックな手続きは、境界のメソッド(`drop`)が終わり panic しないことを仮定する(`docs/REFERENCE.md`「Contracts」)。具体的な型を渡す total な関数(`play_quiet`、`play_relay`)で、それが検査される。
- 例として、データを持つメッセージ `Note`(送り手の位置と語の列 `Vec<u64>`。契約からは `ℕ × List ℕ`)と、受け取ったメッセージをそのまま runtime 0 のワーカー 0 へ送るアクター `Relay` を書いた(`specs/Lib.antt` の `relay`)。`play_relay` は、メッセージの型が `Note` の Kernel で、最初の状態から操作の列を行う。例のアクター `Quiet` は `u64` の Kernel のままである(`impl Actors<u64, u64, u64> for Quiet`)。

**契約から見た値。** Rattle の型引数 `M` は、契約では AnTT の型 `M`(その値の型)に見える(上流の `tests/programs/queue/tasks` の `impl<T> Model for Node<T>` が `List T` と書く形)。`Kernel<M, O, S>` は `CState M O S ℕ` に、`Acc<M, O, S>` は `CAcc M O S ℕ` に、trait のメンバーは `Self → specs.CActors M O S ℕ` に見える。契約の式は §2.1〜§2.6 と同じで、型だけが変わった。

    impl<M: Drop, O: Drop, S: Drop> Kernel<M, O, S> {
        pub fn deliver(&mut self, cfg: &Config, d: Dest, m: M) -> SendResult<M>
            requires { self.old.seq ≤ cfg.now.seq_max }
            ensures { (self.new, result) ≡ specs.c_deliver cfg.now d m self.old }
        pub fn tick<A: Actors<M, O, S>>(self, cfg: &Config, sh: &Shape, act: &A) -> Outcome<M, O, S>
            requires seq { … }  requires bounded { … }
            ensures { result ≡ specs.c_tick cfg.now sh.now specs.c_first (A-Actors.actors act.now) self }
    }
    impl<M: Drop, O: Drop, S: Drop> Acc<M, O, S> {
        pub fn play<A: Actors<M, O, S>>(self, cfg: &Config, sh: &Shape, act: &A, ops: Vec<Op<M>>)
            -> (Acc<M, O, S>, Vec<HostOut<M, O>>)
            requires seq { … }  requires bounded { … }
            ensures {
                result ≡ (specs.c_play cfg.now sh.now specs.c_first (specs.with_actors (A-Actors.actors act.now) ops) self,
                          specs.c_answers cfg.now sh.now specs.c_first (specs.with_actors (A-Actors.actors act.now) ops) self)
            }
    }

`requires` と、上限が保たれることの `ensures`(通し番号と世代の列)は、§2.5 のままである。変わったのは次の2つである。

- **操作の表し方。** §2.5 では、`Op` は契約からアクターを受け取る関数(`CActors ℕ ℕ ℕ ℕ → COp ℕ ℕ ℕ ℕ`)に見えた。`Op<M>` はメッセージの型しか持たないので、その値の型は `O` と `S` を名指せない。`Op<M>` を `specs/Lib.antt` のデータ `HostOp M`(`do_tick`、`do_advance`、`do_inject`、`do_drain`、`do_shutdown`)に見せ、アクターを渡して `refine/` の操作にする関数 `c_op_of` を書いた。`operate` と `perform` の契約は `(op (A-Actors.actors act.now))` を `(specs.c_op_of (A-Actors.actors act.now) op)` に、`with_actors` は各要素に `c_op_of` を当てる形にした。
- **操作の列を値で受け取る。** `play`、`play_from_start` は、操作の列を `&Vec<Op>` でなく `Vec<Op<M>>` で受け取る。操作はメッセージを持つので、列から取り出して動かす(下)。契約は `ops.now` でなく `ops` を見る。

**動かし方。** §2.1〜§2.6 の実装は、`u64` をコピーしていた箇所が6つあった。それぞれ次のようにした。

- **deliver と notify の段階。** どちらも、ワーカーが Ready なら実行キューに入れるために、段階を `*stage` でコピーしていた。Ready の段階は状態を持つので、コピーできない。Kernel の手続き `wake_worker` が段階をその場で借りて読み、実行キューを書き換える(`wake` は `&Stage<S>` を受け取る)。契約は、生存の段階を取り出す `specs.stage_of`(生存していなければ created)で述べる。`notify_slot` は段階を引数に取らず、契約は `c_notify_slot … (specs.stage_of (specs.get_or self.old.st.workers v specs.c_dead).life) slot self.old` である。deliver は、Mailbox に入れる前に `wake_worker` を呼ぶ。
- **TickBegin。** 段階と、Mailbox の先頭のメッセージをコピーしていた(`Next::TakeMsg(s, m)`)。何をするかを、ワーカーを読むだけで、メッセージも状態も持たない計画(`Begin`: 何もしない、init、通し番号 `s` のメッセージ、位置 `x` の slot)として決める。`refine/` の `c_next_event` の場合分けを、その場で行う(§2.4 の `next_event` と `Next` は外した)。それから、状態を `mem::replace(stage, Stage::Running)` で段階から取り出し、メッセージを `mailbox.remove(0)` で Mailbox から取り出して、どちらも答え(`StartStep`)へ動かす。到達しない分岐は `unreachable!()` で、それが到達しないことは既定のタクティクが、先に読んだワーカーの値から示した。
- **TickEnd。** 段階と結果をコピーしていた。`allowed`、`is_init`、`is_step`、`outcome` は参照を受け取る。
- **呼び出しの列と操作の列。** `*c` と `*op` で列の `i` 番目をコピーしていた。`run_body` と `play_from` は列を値で受け取り、`get(0)` で空かを見てから、`remove(0)` で先頭を取り出して動かし、残りで自分を呼ぶ。契約は `c_body (drop i calls) r` でなく `c_body calls r` になった。

メッセージを返すところ(受理されなかった送信の `SendResult`、満杯の出力の `EmitResult::Full`)は、もともと受け取った値をそのまま返していたので、変えていない。

**証明。** 手で答えた契約のゴールはない。補題を13個足し、タクティクの規則に加えた(`proofs/` は全体で293個)。

- `stage_of` の式(2個、`Equations.antt`)。
- 列の先頭を取り出す形の式(4個、`Operate.antt`)。`get(0)` が `none` なら `c_body l r ≡ [ c_tick_end_in r ]`、`some e` なら `c_body l r ≡ c_call_input e ∷ c_body (drop 1 l) r`(`body-empty`、`body-head`)。`with_actors` も同じ形(`with_actors-empty`、`with_actors-head`)。`remove(0)` の後の列(`take 0 l ++ drop 1 l`)を `drop 1 l` にするのは、既定のタクティクが上流の定義から行った。
- `c_op_of` の式(5個)と、例のアクターの `relay` の式(2個)。
- **`proofs/Invariants.antt`。** 再帰の大きさの名前が、impl の型引数を含む形(`impl-Acc-M-O-S-5-climb-size` など)になり、引数の前に型引数と境界(`M O S M-Drop O-Drop S-Drop`)を取る。ジェネリックな関数のループの不変条件(`new_workers`)は、型引数の記録(`new_workers-Generics`)を受け取る形になる。`run_body` と `play_from` の大きさは、型 `M` を含む列の長さである。`M` が `&mut` を含むかもしれないので、大きさがその最後の値によらないこと(ゴール `-settled`)を示す必要があった。列を読むのは要素ごとの `map` なので、`length (map f l) ≡ length l`(`map-length`、帰納法)から出る。
- ほかの補題は、もともと `{Msg Out St Code : Type 0}` についての式だったので、そのまま使えた。

**まだ `u64` に固定しているもの。** 失敗の理由のコード(`Reason::Failed`、`InitErr`、`Fail`。契約からは `CState M O S ℕ` の最後の `ℕ`)。世代、通し番号、時刻、runtime の識別子、位置は、もともと数である。例のアクター `Quiet`(`u64` の Kernel)と `Relay`(メッセージが `Note`、出力と状態が `u64`)は具体的な型である。

**否定的な確認。** 既存の134通りの書き換えの式を新しいコードに合わせ(名前は変えていない)、ジェネリックな Kernel に特有の誤りを7通り足した。141通りすべてを実行し、すべて拒否された(`refused 141, accepted 0`。全体の実行に2時間11分8秒)。

- 式を直したもの。段階を読むところは `wake` と `enqueue` の本体を誤らせる(`deliver-wakes-created`、`deliver-queues-twice`。deliver と notify が使う)。`notify-does-not-wake` は `wake_worker` の呼び出しを消す。`begin-ties-to-message` は計画 `Begin` の比較を誤らせる。`play-skips-op` は取り出した次の操作も捨て、`play-from-second` は最初の操作を捨ててから行う。trait と `Quiet` のメソッドの型を書き換える T-12 の5通りは、型引数の付いた形に合わせた。`model-inject-swaps` は `HostOp` の `do_inject` の引数を入れ替える。
- 型の検査で拒否されるようになったもの(3通り)。観測イベントにメッセージを番号として書く(`begin-message-kind`、`expected u64, found M`)、送信を出力にする(`call-send-as-emit`、`expected O, found M`)、ステップに状態 0 を渡す(`reply-step-state-zero`、`expected S, found i32`)。ジェネリックなコードは、型 `M`、`O`、`S` の値を作れず、受け取ったものを動かすことしかできない。そのため、これらの誤りは証明の前に型で拒否される。
- 最初の実行では、`actor-step-loops-measured` が、誤らせたところではなく、`proofs/Invariants.antt` に足す名前(`impl-Actors-for-Quiet-on_step`)が無いことで拒否された。trait がジェネリックになり、実装の名前が `impl-Actors-u64-u64-u64-for-Quiet-on_step` になったからである。名前を直して、それだけを実行し直し、§2.6 と同じく `loop-st-smaller` だけが残って拒否されることを確かめた。ほかの138通りは、誤らせた手続きか、それを呼ぶ手続きのゴールで拒否された。
- 足したもの(7通り)。どれも型の検査を通り、契約の証明で拒否された。
  - 受理しなかった送信で、渡されたメッセージを Mailbox の先頭と入れ替え、先頭のほうを返す(`deliver-full-returns-other`。deliver の満杯の分岐のゴール)。
  - 満杯のとき、メッセージを捨てて受理したと答える(`deliver-full-drops`。`M: Drop` なので、捨てること自体は型が許す)。
  - 新しいメッセージを Mailbox の先頭に入れる(`deliver-pushes-front`)。
  - TickBegin で、Mailbox の先頭ではなく最後のメッセージを取る(`begin-takes-last-message`)。
  - 状態を取り出した後の段階を Running でなく Created にする(`begin-leaves-created`)。
  - 呼び出しの列を後ろから行う(`body-takes-last`)、操作の列を後ろから行う(`play-takes-last`)。

**ビルドの時間**(2 vCPU)。`refine/` は変えていないので、論理は作り直していない。ジェネリックにした後の最初の通ったビルドは 49.4 秒、`Relay` を足した後は 58.5 秒だった。それまでのビルド(名前の変わった再帰の大きさと `-settled` のゴールで失敗)は、どれも 50 秒前後だった。ジェネリックにする前の最後のビルドは 51.8 秒である(§2.6)。

## 3. まだ確かめていないこと

- **Rattle の側。** 書いたのは Core Semantics §4 の手続きのすべてと、tick の入力の4つと、ホスト操作の5つと、ホスト操作の列である(§2.1〜§2.5)。通し番号と世代の上限は、呼ぶ側が `requires` で示す形のままである。tick と操作の列では、入力と操作の後もそれが成り立つことを `ensures` に書いた(§2.5)。操作の列の契約は、どの tick にも同じアクターを渡す場合である(§2.5)。最初の状態から操作の列を行う関数は書いた(`play_from_start`、§2.6)。入出力をする main(殻)から Kernel を駆動することは、まだしていない。`Config` を `Kernel` に入れて通し番号の上限を構造体の不変条件にすることは、まだしていない。Kernel はメッセージ、出力、状態の型についてジェネリックにした(§2.7)。失敗の理由のコードは `u64` のままである。型付きのファサード(設計書 §8.1 の `Addr<M>`、`Pid<M>`)は、まだ書いていない。アプリケーションの実際のメッセージの型で、アクターのメンバー(`CActors M O S ℕ`)を書く手間は、例の `Relay` のほかは確かめていない。
- **アクターの対応。** ホストから見た tick の定理は、Kernel の側のアクターとモデルのアクターが同じことをする(`ActSim`)と仮定する。Rattle の側では、アクターは trait `Actors` の実装で、その契約から見た値が Kernel の側のアクター(`CActors`)である(§2.5)。実装のメンバーを書くことは、アクターを書く側の仕事になる。実際のアクターで、それがどれだけの手間かは確かめていない。Kernel の側のアクターからモデルのアクターを作ることはしていない。作るには、位置からワーカーへの逆の番号付けと、送信の宛先がメッセージを受け付けるという証明(モデルの `Call` が持つ)が要る。Kernel は受け付けるかを確かめない。
- **宣言から先。** 数で宣言した木(`Decl`)から、`Spec`、`Frame`、`WellFormed`、初期状態を作った。Rattle の側の `Kernel::start` は `c_start n m` を作る。`n` と `m` が宣言のワーカーと Supervisor の数なら、これは `c_init d` である(§2.6)。まだしていないことが2つある。設定ファイルを読んで `Decl` を作ること、Rattle の側の `Config`、`Shape`、`n`、`m` が同じ `Decl` から来ることを契約で結ぶことである。方針や上限の表の長さは検査しておらず、足りなければ既定の値を使う。
- **モデルの性質を実装へ移すこと。** 上限(I-1、I-11)と、操作の後の落ち着き(ステップの外、Stopping でない)は Kernel が到達する状態に移した(`reached-bounds`)。ほかの不変条件(I-2〜I-10、I-12)は移していない。Rattle の側の `requires` はこの形の言明で示せるが、Rattle の側の契約から `reached-bounds` を使うことは、まだしていない。最初の状態から操作の列を行う場合は、`reached-bounds` を使わず、最初の状態と操作の `ensures` で示した(§2.6)。
- **停止性(T-12)。** 停止しないアクターが拒否されるのは、アクターのメソッドの本体か、アクターを Kernel に渡す total な関数である。どちらも無ければ受理される(§2.6)。trait のメソッドに `spec` を書いて、すべての実装に停止を課すことは試していない。State、Message、出力の Drop の停止性(設計書 §6.4)は、ジェネリックな手続きでは境界の仮定である。具体的な型を渡す total な関数(`play_quiet`、`play_relay`)で検査されるが、停止しない `drop` を持つ型を渡して拒否されることは確かめていない(§2.7)。

## 4. 次の作業

1. Rattle の側で Core Semantics §4 の手続きのすべてと、tick の入力の4つと、ホスト操作の5つと、ホスト操作の列を書いた(§2.1〜§2.5)。最初の状態を作り、そこから操作の列を行うとき `requires` が契約から出ることを示した(§2.6)。Kernel をメッセージ、出力、状態の型についてジェネリックにした(§2.7)。次は、入出力をする main から、アクターを Kernel に渡す total な関数を呼ぶ形で、Kernel を駆動する(ADR-028)。
2. Kernel の手続き、ホスト操作、操作の列は、すべて `refine/` に書いて一致を証明した。
3. 数で宣言した木から、`Spec`、`Frame`、`WellFormed` と初期状態を作った(`Declared.antt`)。Rattle の側の最初の状態は `c_start` で、`c_init` と同じものである(§2.6)。次は、設定ファイルから `Decl` を作る。

## 5. GitHub Actions での Rattle の側の検査

Rattle の側も、GitHub Actions のワークフロー `rattle`(`.github/workflows/rattle.yml`)で検査する。上流を固定したコミット(`3237c14`)で取得し、`spike/rattle/vm.sh sync` と同じ配置を `infra/ci/rattle-layout.sh` で作って、上流のワークスペースで `bazel build //uar/runtime/kernel:uar_kernel` を実行する(Phase 4 からは、ホストアダプタのクレート `//uar/runtime/adapter:uar_adapter` も。`docs/phase4.md` §4)。契約、定理、型付けの検査はこのビルドに含まれ、1つでも通らなければ失敗する。`runtime/`、`refine/`、`proofs/`、`spike/rattle/` を変える push と pull request で動く。

- **コンパイラ。** 上流はコンパイラのバイナリを配布していないので、ランナーでブートストラップ(`rattle/bootstrap.sh` の Stage 0〜5)を行う。標準のランナーのジョブは6時間で止まるので、`infra/ci/rattle-bootstrap.sh` が段階を時間の内に進められるだけ進め、残りを次のジョブに渡す(最大4ジョブ、`.github/workflows/rattle-bootstrap.yml`)。Stage 1 は途中から続けられる。ほかの段階は、残りの時間が足りなければ次のジョブで初めから行う。できた `build/rattle` は、固定したコミットを鍵にして actions/cache に置き、次からはブートストラップを行わない。7日使われないキャッシュは消されるので、週に1回ワークフローを動かす。
- **Bazel のキャッシュ。** リポジトリキャッシュとディスクキャッシュを actions/cache に置く。鍵は、固定したコミットと、`uar/` が足すモジュール(`spike/rattle/*/NAME.MODULE.bazel` と `Cargo.lock`)である。ディスクキャッシュは圧縮して約 1.5 GB ある。すべての結果がキャッシュから得られた実行では、保存し直さない。
- **ミュータント。** `runtime/negative/mutants.sh` は、Actions のタブから入力 `mutants` を付けて起動したときだけ動かす。すべてを4つのランナーに分けて同時に動かし、1つでも受理されれば失敗する。マージの前に push で一度動かし、その時点の87通りすべてを拒否した(実行 [53078833639](https://github.com/tk42/uar/actions/runs/53078833639)、`accepted 0`、4つのランナーで約7分)。
- **ディスクとメモリ。** 2027-01-01 のランナーのイメージは、ディスクに 89 GB の空きがあった。ブートストラップが使ったのは約 23 GB である。空きが 40 GB を切るときだけ、使わないツールチェーンを消す。メモリは 16 GiB なので、16 GiB のスワップを足す。

**時間**(2027-01-01。AMD EPYC 7763、4 vCPU、16 GiB)。

| 実行 | キャッシュ | 全体 | 内訳 |
| --- | --- | --- | --- |
| [53046616381](https://github.com/tk42/uar/actions/runs/53046616381) | なし | 4時間39分 | ブートストラップ 4時間18分(Stage 0 が13分、Stage 1 が3時間4分、Stage 2 が44分、Stage 3 が9分、Stage 4 が5分、Stage 5 が3分。2ジョブ)。`bazel build` 12分37秒(上流の標準ライブラリと論理の検査を含む74アクション) |
| [53078500864](https://github.com/tk42/uar/actions/runs/53078500864) | あり | 2分 | `bazel build` 25秒(74アクションのうち66がディスクキャッシュから、8が Bazel の内部のもの) |

ブートストラップは VM(12 vCPU)の 4時間8分とほぼ同じだった。この実行では、Stage 2 を次のジョブに回す見積もりが大きすぎたので、2ジョブになった。見積もりを直したので、同じ速さなら1ジョブに収まる。
