# Phase 1 の進み具合

Phase 1 は、Core Semantics(`docs/semantics.md`)の AnTT モデルを書き、その上で不変条件と性質を証明する段階である。本書は、何をモデルにしたか、何を証明したか、何がまだかを記録する。

**状態(2026-12-31):** モデルの定義は §1〜§5 を一通り書き終えた。証明したのは、実行キューの補題、不変条件 I-4、I-5、I-6、I-7、I-12、I-3 のうち容量の部分、そして I-6 から出る TickBegin の性質である。残りの不変条件(I-1、I-2、I-3 の順序の部分、I-8〜I-11)、S-1〜S-11、BW-1〜BW-3 は未証明である。

## 1. できていること

検査は GitHub Actions のワークフロー `antt` で行う。実行 [52880160905](https://github.com/tk42/uar/actions/runs/52880160905) で、`proofs/` の 593 宣言がすべて受理された。

| モジュール | 内容 | Core Semantics の対応箇所 |
| --- | --- | --- |
| `Uar/Types.antt` | 静的パラメータ(`Spec`)、方針関数、状態 Σ、初期状態 | §1、§2 |
| `Uar/Io.antt` | 入力、内部出力、観測イベント、ホスト向け出力 | §3 |
| `Uar/Step.antt` | 補助手続きと遷移関数 `step`、`host`、入力列の実行 `run` | §4、§5 |
| `Uar/Queue.antt` | 実行キューの操作と補題(証明済み) | §4.1、I-6 の準備 |
| `Uar/Update.antt` | 関数の一点更新と補題(証明済み) | — |
| `Uar/Cases.antt` | 場合分けの補題(証明済み) | — |
| `Uar/Tree.antt` | ツリーの整形式性(定理の前提) | §2.2 |
| `Uar/Outputs.antt` | I-12 の証明 | §7 |
| `Uar/Running.antt` | I-5 と I-7 の証明 | §7 |
| `Uar/Due.antt` | I-6 の証明 | §7 |
| `Uar/Progress.antt` | TickBegin が step を始めることの証明 | §5.1 |
| `Uar/Local.antt` | ワーカーごとの不変条件のための汎用の定理 | — |
| `Uar/Mailbox.antt` | I-4 と、I-3 の容量の部分の証明 | §7 |
| `Uar/Example.antt` | 小さなツリーと、その上での実行 | — |

### 1.1 証明したもの

**I-12(`Uar/Outputs.antt` の `reachable-balanced`)。** 初期状態から、任意のスケジューラ(`pick`)と任意の入力列で到達するすべての状態で、`drained ++ outbox = emitted` が成り立つ。入力列が整形式であることは仮定していない。整形式でない入力は状態を変えないためである。

証明の形は次のとおり。Outbox と2つの ghost の列に触れるのは CtxEmit と Drain だけである。それ以外の手続きと遷移が3つの列を変えないことを、`Uar/Step.antt` の定義ごとに1つずつ補題にした(約50個)。CtxEmit と Drain については等式を直接示した。残りの不変条件も、同じ形で「その遷移が触れない成分は変わらない」という補題を積み上げることになる。

**I-5 と I-7(`Uar/Running.antt` の `reachable-inv`)。** 初期状態から、任意のスケジューラと任意の入力列で到達するすべての状態は、次のどちらかである。

- **step の間にある。** `running = None`。Initializing または Running のワーカーは無い。phase は Stopping でない。phase が Stopped なら、キューは空で、Live なワーカーは無く、稼働中の Supervisor も無い。
- **ワーカー w の step の中にある。** `running = Some(w)`。w は Initializing か Running で、他のワーカーはそうでない。phase は Stopped でない。phase が Stopping なら、w は Running である。

Core Semantics §7 の文言に合わせた形は、ここから導いて別の定理にした。`busy-is-running` と `running-is-busy` が I-5、`stopping-in_step` と `stopped-halted` が I-7 である。

2つを別々には証明できなかった。I-5 を保つには「step の間は Stopping でない」が要り、I-7 を保つには「step の間は誰も実行中でない」が要る。そこで一つの不変条件にまとめた。

前提は、ツリーの整形式性のうち「どのワーカーも `workers` にちょうど1回現れる」だけである(`Uar/Tree.antt` の `WellFormed`)。使うのは1か所で、halt がすべての Live な世代を終了させることを示すところである。例のツリーがこの前提を満たすことは `Uar/Example.antt` の `spec-wf` で示した。入力列の整形式性は、I-12 と同じく仮定していない。

証明の途中で、モデルについて次のことを確かめた。

- Stopping の間に init の結果を受け取る場合は、TickEnd の検査(`fits_step`)だけで排除できる。I-7 を先に仮定する必要はない。
- `start_subtree` は、Supervisor を稼働中に戻す処理を、Stopped かどうかを見ずに行う。呼出し側はすべて Stopped でないことを確かめてから呼ぶので、不変条件は保たれる。補題は「Stopped でない」を前提に取る形にした。
- Stopping は CtxSend の中か Inject の中でしか始まらない。Inject の中で始まったときは、同じ遷移の中で halt する(§6 のとおり)。

**I-6(`Uar/Due.antt` の `reachable-queued`)。** ワーカーが「実行待ち」であるとは、世代が Live で、stage が Created であるか、Ready で保留イベントを持つことである(`due`)。初期状態から、任意のスケジューラと任意の入力列で到達するすべての状態で、実行待ちのワーカーはキューにちょうど1回現れ、それ以外のワーカーは現れない。「キューにある」と「重複がない」を、現れる回数についての一つの等式で述べている。

前提は I-5・I-7 と同じ `WellFormed` だけである。証明は I-5 を使う。TickEnd で step を終えたワーカーを Ready に戻すとき、そのワーカーがキューに無かったことが要り、それは「step の中のワーカーは Initializing か Running である」から出る。ほかの遷移は、I-6 だけで I-6 を保つ。

証明の途中で、モデルについて次のことを確かめた。

- notify が slot を Pending にするのは、対象が監視者の watches にあるときだけである。この検査があるので、Pending の slot は必ず `nextEvent` に拾われ、Ready の監視者は実行待ちになる。
- Pending の slot を上書きするとき、監視者はすでにキューにある。キューを触らないのは正しい。
- Stopping の間の TickEnd は、ワーカーを Ready に戻してもキューに入れない。この時点で I-6 は一度崩れるが、同じ遷移の中の halt がキューを空にし、すべての世代を終了させるので、遷移の後では成り立つ。

**TickBegin の性質(`Uar/Progress.antt` の `tick_begin-begins`)。** I-6 が成り立ち、step の間にあり、Stopped でない状態で、スケジューラがキューにあるワーカーを返すなら、TickBegin は必ずそのワーカーの init か step を始める。Round Robin(キューの先頭を返す)はこの条件を満たす(`round_robin-begins`)。スケジューラが何も返さなければ、状態は変わらない(`tick_begin-idle`)。

モデルは、スケジューラが選んだワーカーが Live でない、すでに実行中である、Ready だが保留イベントが無い、という場合に NoStep を返す(§2 の表の8)。この定理は、スケジューラがキューから選ぶかぎり、それらの場合に到達しないことを示す。証明には「`nextEvent` が選んだ slot は Pending である」が要り、これも示した。

**ワーカーごとの不変条件(`Uar/Local.antt` の `reachable-each`)。** ワーカーとその世代(世代なし、または stage・mailbox・slot の組)だけについての性質は、モデルが世代に加える8通りの変更のそれぞれで保たれるなら、到達可能なすべての状態のすべてのワーカーで成り立つ。8通りは、世代の終了、開始、Down の通知、メッセージの受理、init の開始、メッセージの取り出し、Down の取り出し、step の終了である(`Local`)。遷移を一通りたどる証明をこの定理で一度だけ行い、個々の不変条件は8つの場合を示せば済むようにした。

**I-4 と、I-3 の容量の部分(`Uar/Mailbox.antt` の `reachable-good`)。** 上の定理の実例である。到達可能なすべての状態で、mailbox のメッセージはすべてそのワーカーの受理述語を満たし、mailbox の長さは `cap` 以下である。

- I-4 は入力の型に依存する。送信の入力(`ctx_send_in`、`inject_in`)は、宛先がメッセージを受理することの証明を引数に持つ。型付きファサードが保証する事柄を、モデルでは入力の前提として表している(P-04 のモデル段階)。
- 容量は「長さ < cap + 1」の形で述べた。単項の自然数で順序の補題を増やさないためである。
- I-3 の残り(通し番号が先頭から狭義に増加する)は、通し番号の順序を扱うので、数の表現を決めた後にする。

**実行キューの補題(`Uar/Queue.antt`)。** 判定可能な等号を持つ任意のワーカー型について証明した。Phase 0 の項目7で未確認として残した「ワーカーを固定しない証明の書きやすさ」は、この範囲では問題がなかった。

- `enqueue` は、キューに無かったワーカーをちょうど1回入れ、すでにあるワーカーの回数を変えず、他のワーカーの回数も変えない。
- `enqueue` は末尾に加えるので、あるワーカーより前に並ぶワーカーの列を変えない(BW-1 の準備)。
- `remove` は、対象のワーカーを0回にし、他のワーカーの回数を変えない。
- リストに現れるワーカーは、逆順にしたリストにも現れる(halt は宣言の逆順に終了させる)。

「キューに現れる回数」を自然数の等式で述べる形にした。こうすると、I-6 の「キューにある」と「重複がない」が一つの等式になり、標準ライブラリの `Mem` や `Nodup`(命題切り詰めを伴う)を使わずに済む。

### 1.2 評価で確かめたもの

モデルは実行できる。ワーカー2つ(`wa` は `wb` を watch する)と Supervisor 1つのツリーで、2つの入力列を実行し、結果を定理として固定した。証明ではなく、特定の入力に対する計算結果の確認である。

| 定理 | 確かめたこと |
| --- | --- |
| `scenario-log-is` | 観測イベントの列。メッセージ(通し番号1)が Down(通し番号2)より先に渡る。Down は終了した世代と理由を運ぶ。窓の中の2回目の失敗で根が再起動を諦め、部分木を終了させてから Runtime が止まる |
| `scenario-phase-is` | 最初の停止理由が保たれる。後からの `shutdown` で置き換わらない |
| `scenario-drained-is` | 受理された出力は、Runtime の停止後も `drain` で取り出せる |
| `coalesce-log-is` | 窓の外の2回目の失敗は、再起動で応じる |
| `coalesce-down`、`coalesce-down-obs` | 同じ対象の2回の終了に対して Down は1つ。最後の終了の世代と理由を運び、通し番号は最初のものを保つ |

2つ目の実行は、`wb` を優先するスケジューラで行った。遷移関数が `pick` を引数に取ることの確認でもある。

### 1.3 成功が空虚でないことの確認

- **遅いカーネルでの再検査。** `reachable-inv`(I-5 と I-7)、`reachable-queued`(I-6)、`tick_begin-begins`、`reachable-good`(I-4 と I-3 の容量)、`reachable-balanced`(I-12)、`Queue` の補題2つ、`scenario-log-is`、`coalesce-down` が `passed`。公理なし、ネイティブコードに依存した項目は 0。
- **変異テスト。** モデルを1か所だけ壊した写しを作り、AnTT が拒否することを確かめる(`tests/negative/antt/mutants.sh`)。モデルに対する変異は21通りで、すべて拒否された。
  - 評価が見つけるもの: Down をメッセージより先に渡す、再起動の予算を無視する、再起動の試行を履歴に残さない、slot の上書きで通し番号を取り直す、Down に誤った世代を入れる。
  - I-12 の証明が見つけるもの: emit が受理の記録を残さない(`ctx_emit-balanced`)、drain が Outbox を空にしない(`do_drain-balanced`)、halt が Outbox を消す(`halt-outs`)。括弧の中は、拒否されることを検査している宣言である。プロジェクトのどこかが拒否されるだけでは合格にしない。
  - I-5 と I-7 の証明が見つけるもの: halt がキューを空にしない(`halt-calm`)、Inject がカウンタ枯渇の後に halt しない(`do_inject-inv`)、TickBegin が `running` を設定しない(`begin_life-inv`)、TickEnd が stage を Ready に戻さない(`settle_life-quiet`)。
  - I-6 の証明が見つけるもの: 世代の終了でキューから除かない(`end_generation-queued`)、TickBegin でキューから除かない(`begin_life-queued`)、メッセージの受理で起こさない(`deliver_live-queued`)、Down の通知で起こさない(`notify_slot-queued`)、保留イベントが無いのにキューへ戻す(`settle_life-queued`)。
  - TickBegin の性質の証明が見つけるもの: mailbox が空のとき、Pending の Down を取り出さない(`begin_next-begins`)。
  - I-3 と I-4 の証明が見つけるもの: 満杯の検査をしない(`deliver_live-each`)、取り出したメッセージを mailbox に残す(`begin_ready-each`)。
  - 補題が見つけるもの: キューに二重に入れる。

## 2. モデル化で決めたこと

Core Semantics の擬似コードを関数として書くにあたり、次のように定めた。意味を変えるものはない。

| # | 事項 | 定め |
| --- | --- | --- |
| 1 | 手続きの型 | 状態と観測イベントの列を持つ `Acc` から `Acc` への関数。halt に移行した後の処理は `unless_stopped` で打ち切る |
| 2 | decide と escalate の相互再帰 | `Spec` に「各 Supervisor の祖先の列(親が先頭、根が末尾)」を持たせ、その列についての構造的再帰(`climb`)にした |
| 3 | 部分木 | `children` は持たない。ワーカーの親と Supervisor の祖先の列から、部分木への所属を計算する。宣言順は `workers` の並び |
| 4 | slot | すべてのワーカーを添字とする関数。watch していない相手の slot は Empty のまま |
| 5 | watchers(x) | `workers` を宣言順に走査し、x を watches に含むものを選ぶ |
| 6 | `Accepts` | 送信の入力(`ctx_send_in`、`inject_in`)が、受理の証明を引数に持つ |
| 7 | `pick` | キューを受け取り、ワーカーを返すか何も返さない関数。Round Robin は先頭を返す |
| 8 | 到達不能な場合 | 不変条件が排除する場合(たとえばキューにあるのに Live でない)は、状態を変えずに NoStep か Invalid を返す |
| 9 | 満杯の判定 | `|mailbox| < cap` のときだけ受理する。I-3 の下では `|mailbox| = cap` の判定と同じ |
| 10 | StartInit | ワーカーと世代番号を運ぶ。runtime 識別子は Runtime のものなので省いた |
| 11 | 数 | 標準ライブラリの単項の自然数。下記 §4 を参照 |

## 3. まだ無いもの

- **証明。** I-1、I-2、I-3 の順序の部分、I-8〜I-11、S-1〜S-11、BW-1〜BW-3。
- **ツリーの整形式性の残り。** いまあるのは「どのワーカーも `workers` にちょうど1回現れる」だけである。`ancestors` が親をたどった列である、watches が自分自身を含まず重複しない、`cap ≥ 1`、`W ≥ 1` は、それを使う証明を書くときに `WellFormed` に加える。`Runtime::new` の検査(§2.2)に対応する。
- **ホスト操作 `tick`。** いまあるのは入力1つごとの遷移である。TickBegin から TickEnd までをまとめた操作と、その結果(Progress、Idle、Stopped)は未定義である。整形式な入力列の定義(§3.3)もまだ無い。
- **監視ツリーが2段以上の例。** 例は Supervisor が1つなので、親への再帰的なエスカレーションと部分木の再起動は、評価でも確かめていない。

## 4. 決める必要があること

**数の表現。** いまは標準ライブラリの単項の自然数を使っている。計算でき、ネイティブコードに依存しない。一方、算術の自動証明(`omega`)は AnTT のネイティブな自然数にしか使えず、`nat` 拡張が要る。I-1、I-2、I-3、I-10、S-3、S-8 は順序と加減算の証明を含む。

Rattle の契約からモデルを参照する(設計書 §14.1 の項目8)ときに、Rattle の整数がどちらの自然数に対応するかで、この選択は決まる可能性が高い。項目8の結果を見てから決める。それまでは、算術を含まない不変条件(I-9)を進める。I-11 は長さの比較を含むので、数の表現を決めた後にする。

## 5. 次の作業

1. I-9 を証明する。`ancestors` についての整形式性が要る。
2. ホスト操作 `tick` と整形式な入力列を定義する。BW-1〜BW-3 の言明に要る。
3. 数の表現を決めた後、I-1、I-2、I-3 の順序の部分、I-8、I-10、I-11 を証明する。
4. S-1〜S-11、BW-1〜BW-3 に進む。
