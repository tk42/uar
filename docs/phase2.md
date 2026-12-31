# Phase 2 の進み具合

Phase 2 は、Actor Kernel を Rattle で書き、その操作が Phase 1 のモデル(`proofs/`)の手続きと一致することを証明する段階である(設計書 §14.3)。本書は、何を決めたか、何を証明したか、何がまだかを記録する。

**状態(2026-12-31):** 数の表現を決めた。実装とモデルの間に置く層(`refine/`)を作り、手続きの3つ(deliver、endGeneration、halt。Core Semantics §4.2、§4.3、§4.7)と、tick を除くホスト操作の4つ(advance、inject、drain、shutdown。§3.3)について、その層とモデルの一致を証明した。Rattle のコードはまだ書いていない。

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
| 実装 | Rattle(未着手) | `u64`、`usize` | 配列の添字 | VM |

- Kernel の関数は、モデルの手続きを、同じ場合分けのまま書き直したものである。名前はモデルの名前に `c_` を付けた。
- Rattle の契約は、この層の関数に対して述べる予定である。この層は Rattle の契約が見る型(ネイティブな数、列、`Option`、`Bool`)だけで書いてあるので、契約の証明は既定のタクティクに任せやすいと見込んでいる。**これは見込みであり、まだ確かめていない**(§3)。
- モデルとの一致は、この層とモデルの間で証明する。Rattle に依存しないので、GitHub Actions で検査できる。VM を使うのは Rattle の側だけになる。

`refine/` は2つ目の AnTT のプロジェクトで、モデルと、上流のネイティブな数のライブラリを取り込み、`nat` 拡張を有効にする。`proofs/` は拡張なしのままで、遅いカーネルでの再検査も変わらない。

## 2. 証明したこと

検査は GitHub Actions のワークフロー `antt` で行う。実行 [52943751493](https://github.com/tk42/uar/actions/runs/52943751493) で、`refine/` の 151 宣言がすべて受理された。同じ実行で `proofs/` の 1576 宣言も受理されている。

| モジュール | 内容 | 宣言 |
| --- | --- | --- |
| `Numbers.antt` | `unary` と、数の判定と演算の一致 | 9 |
| `Kernel.antt` | 状態(`CState`)、設定(`Config`)、観測イベント(`CObs`)、enqueue(§4.1)、deliver(§4.2)、endGeneration(§4.3)、halt(§4.7) | 34 |
| `Sim.antt` | 番号付け `Frame`、状態の対応 `Sim`、実行キューについての補題 | 34 |
| `Deliver.antt` | deliver が `Sim` を保ち、同じ答えを返すこと | 7 |
| `Halt.antt` | endGeneration と halt が `Sim` を保ち、同じ観測イベントを出すこと | 9 |
| `Ops.antt` | ホスト操作の結果(`CResult`)、advance、inject、drain、shutdown | 13 |
| `Host.antt` | 4つのホスト操作が `Sim` を保ち、同じ答えと同じ観測イベントを出すこと | 21 |
| `Sample.antt` | モデルの例の木に番号を付けたものと、その上の deliver、halt、ホスト操作の評価 | 24 |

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

`Agree p q` は、2つの結果の状態がまた `Sim` で対応し、2つの返り値(`Accepted`、`Full` など)が等しいことである。`ASim` は、状態が `Sim` で対応し、そこまでの観測イベントの列が対応することである。`RSim` は、ホスト操作の結果について、状態が `Sim` で対応し、答え(`adv_ok`、`injected accepted`、`drained_out` の列など)が等しく、観測イベントの列が対応することである。つまり、対応する状態から同じ手続きを行うと、対応する状態に移り、同じ答えを返し、同じ観測イベントを出す。

ホスト操作の証明は、deliver と halt の定理を使い、ほかには、ステップの途中かどうか(`running`)とフェーズの判定が両側で同じになることと、時刻の加算と減算の変換(`Numbers.antt`)だけを使う。drain は、モデルが持つ取り出し済みの列(`drained`)を Kernel は持たない。`Sim` はこの列を対応させていないので、Kernel は取り出したものを捨ててよい。

**空虚でないことの確認。**

- `Sample.antt` で、モデルの例(`proofs/src/Uar/Example.antt` の、Supervisor 1つとワーカー2つの木)に番号を付け、`Frame` の仮定をすべて満たした。初期状態どうしが `Sim` で対応することも示した(`first-sim`)。定理の仮定は満たせる。
- 同じモジュールで、Kernel の手続きを具体的な状態で評価した。どれも `refl` で通る。
  - deliver。`wa` へ `ping` を送ると、返り値は `Accepted`、メッセージは通し番号 0 で位置 0 の Mailbox に入り、次の通し番号は 1 になり、実行キューは変わらない。
  - halt。初期状態で行うと、観測イベントは「位置 1 のワーカーの終了、位置 0 のワーカーの終了、runtime の停止」の順になり、フェーズは Stopped、Supervisor は稼働していない状態になる。
- Kernel の定義を1か所ずつ誤らせた28通りを、すべて拒否した(`tests/negative/antt/refine.mutants`)。どれも、名指しした証明の中で拒否されている。
  - deliver(11通り): 通し番号を進めない、容量を1つ多く見る、メッセージに次の番号を付ける、隣の位置に書く、created のワーカーをキューに入れる、キューに二重に入れる、Pid の世代を見ない、Addr 宛てに Gone を返す、停止後に受理する、別の runtime 宛てを配送する、満杯なのに受理する。
  - endGeneration と halt(7通り): 終了したワーカーをキューに残す、終了の観測イベントに次の世代を書く、生存していないワーカーを終了させる、ワーカーを宣言の順に終了させる、Supervisor を稼働中のままにする、キューを空にしない、停止の観測イベントを出さない。
  - ホスト操作(8通り): advance が時刻の上限を今の時刻から数えない、advance が時刻を進めない、停止後の advance に `adv_ok` を返す、inject が宛先の番号を取り違える、inject が Stopping のまま停止しない、drain が Outbox を空にしない、停止後の shutdown に `host_invalid` を返す、shutdown が別の停止理由で止める。
  - その他(2通り): `unary` が1つ数え落とす、例の2つのワーカーを同じ位置に置く。

- 同じモジュールで、ホスト操作を例の初期状態で評価した。inject は `injected accepted` を返す。advance で 3 進めると時刻は 3 になり、上限 20 を越えて 21 進めると `adv_stopped counter_exhausted` を返す。drain は空の列を返す。shutdown は「位置 1 のワーカーの終了、位置 0 のワーカーの終了、runtime の停止(host_shutdown)」を観測し、`shut_down host_shutdown` を返す。inject の一致の定理を例に当てはめたもの(`sample-inject-agrees`)も通る。

**遅いカーネルでの再検査。** 同じ実行で、`deliver-sim`、`halt-sim`、`advance-sim`、`inject-sim`、`drain-sim`、`shutdown-sim`、`first-sim`、`sample-agrees`、`sample-inject-agrees` を遅いカーネルで再検査した。9つとも通った。公理は使っていない。`proofs/` の定理と違い、ネイティブコードの答えに依存する。`deliver-sim` は 1506 項目に依存し、そのうち 160 項目がネイティブコードの答えを使っている。`halt-sim` は 1468 項目に依存し、そのうち 135 項目である。ホスト操作では、`inject-sim` が最も多く、1708 項目に依存し、そのうち 194 項目である。

## 3. まだ確かめていないこと

- **Rattle の側。** Rattle のコードは書いていない。次のことは未確認である。`refine/` を Rattle の論理にライブラリとして取り込めるか(`nat` 拡張を使うライブラリである)。Rattle の構造体の契約上の値を `CState` にできるか。Kernel の関数に対して述べた契約を既定のタクティクが解くか。Kernel の関数は `unfoldable` で書いてあり、既定のタクティクからは中身が見えない。`abbrev` にする必要があるかもしれない。
- **ほかの手続き。** 証明したのは deliver、endGeneration、halt と、tick を除くホスト操作である。notify、startWorker、startSubtree、decide、terminate、TickBegin、TickEnd と、それを使う tick は、Kernel の側の定義もまだ無い。
- **watch slot の対応。** ここまでの手続きは slot に触れない。slot の列がモデルの slot をどう表すかは、`Frame` の引数(`Slots`)にしてあり、まだ定義していない。notify を書くときに決める。
- **番号付けを作ること。** `Frame` は例の木について手で作った。設定(ツリーの宣言)から `Spec` と `Frame` を作り、モデルの整形式性(`WellFormed`)を示すことは、まだしていない。
- **モデルの性質を実装へ移すこと。** Phase 1 の定理(I-1〜I-12 など)はモデルの状態について述べてある。`Sim` を通して Kernel の状態についての言明にすることは、まだしていない。

## 4. 次の作業

1. Rattle の側で、同じ deliver を1つ書く。構造体の契約上の値を `CState` にし、`c_deliver` に対して契約を述べ、VM でビルドする。§3 の最初の項目がここで分かる。
2. Kernel の残りの手続きを書き、それぞれの一致を証明する。ホスト操作のうち tick を除く4つは済んだ。次は TickBegin と TickEnd で、そのために notify、startWorker、decide、terminate が要る。
3. 設定から `Spec` と `Frame` を作る。
