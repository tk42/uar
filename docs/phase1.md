# Phase 1 の進み具合

Phase 1 は、Core Semantics(`docs/semantics.md`)の AnTT モデルを書き、その上で不変条件と性質を証明する段階である。本書は、何をモデルにしたか、何を証明したか、何がまだかを記録する。

**状態(2026-12-31):** モデルの定義は §1〜§5 を一通り書き終えた。ホスト操作(`tick` ほか)と整形式な入力列も定義した。証明したのは、実行キューの補題、不変条件 I-1〜I-12 のすべて、遷移とトレースの性質 S-1〜S-11 のすべて、I-6 から出る TickBegin の性質、ホスト操作の入力が Invalid にならないこと、そして有界待ち BW-1、BW-2、BW-3 である。BW-2 と BW-3 は上界として証明した(§1.1)。Core Semantics の §7〜§9 の言明で、未証明のものは無い。S-8 は、観測列から数える形に述べ直して証明した。その対応は §1.1 に書いた。

## 1. できていること

検査は GitHub Actions のワークフロー `antt` で行う。実行 [52922055673](https://github.com/tk42/uar/actions/runs/52922055673) で、`proofs/` の 1576 宣言がすべて受理された。

| モジュール | 内容 | Core Semantics の対応箇所 |
| --- | --- | --- |
| `Uar/Types.antt` | 静的パラメータ(`Spec`)、方針関数、状態 Σ、初期状態 | §1、§2 |
| `Uar/Io.antt` | 入力、内部出力、観測イベント、ホスト向け出力 | §3 |
| `Uar/Step.antt` | 補助手続きと遷移関数 `step`、`host`、入力列の実行 `run` | §4、§5 |
| `Uar/Queue.antt` | 実行キューの操作と補題(証明済み) | §4.1、I-6 の準備 |
| `Uar/Update.antt` | 関数の一点更新と補題(証明済み) | — |
| `Uar/Cases.antt` | 場合分けの補題(証明済み) | — |
| `Uar/Tree.antt` | ツリーの整形式性(定理の前提)と、部分木についての補題 | §2.2 |
| `Uar/Outputs.antt` | I-12 の証明、S-11 の入力列についての形 | §7、§8 |
| `Uar/Running.antt` | I-5 と I-7 の証明 | §7 |
| `Uar/Due.antt` | I-6 の証明 | §7 |
| `Uar/Progress.antt` | TickBegin が step を始めることの証明 | §5.1 |
| `Uar/Local.antt` | ワーカーごとの不変条件のための汎用の定理 | — |
| `Uar/Mailbox.antt` | I-4 と、I-3 の容量の部分の証明 | §7 |
| `Uar/Subtree.antt` | I-9 の証明 | §7 |
| `Uar/Down.antt` | I-8 の証明 | §7 |
| `Uar/Moves.antt` | モデルが行う変更の一覧と、どの遷移もその列であることの証明 | §4、§5 |
| `Uar/Bounds.antt` | I-1 と I-11 の証明 | §7 |
| `Uar/Budget.antt` | I-10 の証明 | §7 |
| `Uar/Later.antt` | S-1 の証明 | §8 |
| `Uar/Numbers.antt` | I-2 と、I-3 の順序の部分の証明 | §7 |
| `Uar/Began.antt` | S-2、S-3、S-4 の証明 | §8 |
| `Uar/Exits.antt` | S-6 の証明 | §8 |
| `Uar/Restarts.antt` | S-7 と S-9 の証明 | §8 |
| `Uar/Renewed.antt` | S-10 の証明 | §8 |
| `Uar/Pending.antt` | S-5 の証明 | §8 |
| `Uar/Window.antt` | S-8 の証明 | §8、§4.6 |
| `Uar/Waiting.antt` | BW-1 の証明 | §9 |
| `Uar/Handing.antt` | BW-2 の証明 | §9 |
| `Uar/Delivery.antt` | BW-3 の証明 | §9 |
| `Uar/Drained.antt` | S-11 の証明 | §8 |
| `Uar/Host.antt` | ホスト操作、操作の列から入力列への展開、ホスト向け出力。操作の入力が Invalid にならないことの証明 | §3.3 |
| `Uar/Example.antt` | 小さなツリー(Supervisor 1つ)と、その上での実行 | — |
| `Uar/Nested.antt` | 2段のツリーと、その上での実行 | — |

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
- I-3 の残り(通し番号が先頭から狭義に増加する)は、I-2 と合わせて `Uar/Numbers.antt` で証明した。

**I-9(`Uar/Subtree.antt` の `reachable-tidy`)。** 初期状態から、任意のスケジューラと任意の入力列で到達するすべての状態で、稼働していない Supervisor は履歴が空であり、その部分木に Live なワーカーは無く、稼働中の Supervisor も無い。述語 `Tidy` の3つの欄が、§7 の I-9 の3つの主張にそのまま対応する。

前提は `WellFormed` で、今回 `ancestors` についての条件を1つ加えた。「Supervisor の祖先の列は、空であるか、親と、親の祖先の列をつないだものである」(`chain`)。ここから、部分木への所属(`covers`)について次のことを `Uar/Tree.antt` で導いた。

- 推移的である。s の部分木にある t の部分木は、s の部分木に含まれる。
- 循環しない。どの Supervisor も自分自身の祖先ではなく、s の祖先は s の部分木に無い。
- 同じ Supervisor を部分木に含む2つの Supervisor は、一方が他方の部分木にある(根への一本の道の上にある)。

`Tidy` だけでは `Tidy` を保てない箇所が3つあり、それぞれ追加の事実が要る。

- **ワーカーの開始。** 親が稼働中でなければならない。
- **部分木を稼働中に戻す処理。** その Supervisor の祖先がすべて稼働中でなければならない。
- **再起動の試行の記録。** 記録する Supervisor が稼働中でなければならない。

この3つは、次のようにして得られる。terminate が呼ばれるのは Live な世代を持つワーカーに対してだけである(TickEnd は、世代が無いワーカーの結果を受け取らない)。Live なワーカーの親は、I-9 自身により稼働中で、その祖先もすべて稼働中である。エスカレーションは部分木の外の Supervisor を変えないので、この事実は、判断する Supervisor が親、その親、と移っても保たれる。途中の手続きは Runtime を halt させうる。そこで「halt していなければ、Supervisor の状態は前と同じである」という関係(`Mild`)を、世代を終了させる手続きと通知する手続きについて示し、それを通して事実を運んだ。

証明の途中で、モデルについて次のことを確かめた。

- エスカレーションが部分木の Live なワーカーをすべて終了させることは、halt と同じく「どのワーカーも `workers` に現れる」から出る。終了させる対象は `workers` を走査して集めるためである。
- 部分木を稼働中に戻す処理は phase を見ないが、I-9 は phase に触れないので、この処理単独でも I-9 を保つ。I-7 を保つために呼出し側の検査が要ることは、I-5・I-7 の証明で確かめたとおりである。
- I-9 の証明は I-5、I-6、I-7 を使わない。入力列の整形式性も仮定していない。
- `Spec` の `root` と `sups` は、遷移関数でも証明でも使っていない。根として振る舞うのは、祖先の列が空の Supervisor である。`chain` だけでは、そのような Supervisor が複数ある宣言(森)を排除しない。I-9 はそれでも成り立つ。根が1つであることは、それを使う性質(S-9 など)を証明するときに `WellFormed` に加える。

**I-8(`Uar/Down.antt` の `reachable-told`、`pending-current`)。** 初期状態から、任意のスケジューラと任意の入力列で到達するすべての状態で、Pending の slot は次の3つを満たす。

- Live な世代が持っている。モデルでは slot は世代の一部なので、これは構造から出る(`set-live`)。
- 対象は、持ち主の watches にある。
- 対象の最後の終了の世代と理由を運んでいる。「最後の終了が世代 g、理由 r である」(`Last`)は、`lastReason = Some(r)` であり、対象が Live でなければ `gen = g`、Live なら `gen = g + 1` であること、と述べた。§2.1 の `lastTerminated` を、引き算を使わずに書いた形である。

前提は `WellFormed` だけで、入力列の整形式性は仮定していない。I-5、I-6、I-7、I-9 も使わない。

I-8 は遷移の途中では成り立たない。世代が終了してから監視者に通知するまでの間、監視者の slot は古い終了を指している。そこで述語 `Told` は「どの(監視者, 対象)の組について述べるか」を引数に取る。世代の終了は、その対象の組をすべて外す。監視者1つへの通知は、組を1つ戻す。遷移の終わりには、すべての組が戻っている。I-12 までの証明で使った「遷移の前後で同じ述語が成り立つ」という形では書けなかった最初の不変条件である。

I-8 を保つには、I-8 のほかに次の2つが要った。どちらも不変条件の一部として運んだ。

- **Stopped なら Live な世代は無い。** 通知は Stopped の状態では何もしないので、「通知が済めば slot は新しい」と言うには、Stopped の状態に slot が無いことが要る。
- **新しい世代は、世代を持たないワーカーにしか始まらない。** Live な世代の上に新しい世代を始めると、世代番号だけが進み、前の終了を指していた Down が誤った世代を指すことになる。

2つ目は、モデルについて次のことを確かめる形になった。

- ワーカーの再起動は、その世代を終了させた後に行う。
- 部分木の再起動は、エスカレーションの前半が部分木の Live なワーカーをすべて終了させた後に行う(I-9 の証明で示した事実を使う)。
- 部分木のワーカーを宣言順に始めるとき、同じワーカーを2回始めることはない。「どのワーカーも `workers` にちょうど1回現れる」の「1回以下」の側を使うのは、ここが初めてである。

この「世代を持たないワーカーにしか始まらない」は、世代の一意性(I-1、I-2)の証明でも要る。

**モデルが行う変更の一覧(`Uar/Moves.antt` の `reachable-moves`)。** 遷移は、小さな変更の列である。メッセージが mailbox に入る、世代が終了する、slot が Pending になる、ワーカーが始まる、といった変更で、全部で20種類ある。`Moves` はそれを列挙した記録である。各項目は、変更の前後の状態と、追加される観測イベントと、モデルがその場で検査している条件を持つ。たとえば「通し番号を取るのは、番号が残っているときだけ」「履歴に試行を記録するのは、方針関数が Restart を返したときだけ」である。

証明したのは次のことである。状態と観測イベントの列についての性質が、20種類の変更のどれでも保たれるなら、その性質は、任意のスケジューラと任意の入力列で保たれる。`Uar/Step.antt` の定義を一通り辿る証明は、この1回で済む。以後の性質は、20項目を埋めるだけで到達可能なすべての状態について得られる。

この定理が使えるのは、遷移の途中でも成り立ち続ける性質である。上限、順序、観測イベントと状態の対応がそうである。遷移の途中で一度壊れて最後に直る性質(I-5〜I-9)には使えないので、それらは個別に証明した。

性質は観測イベントの列も引数に取る。遷移の内側の手続きは、その遷移の観測イベントだけを持つ列に追記し、遷移の最後にそれまでの列と連結される。証明の中では「それまでの列」を引数として持ち回り、連結の結合則で書き換える。

S-6 のために2点を足した(`MovesAt`、`reachable-moves-at`)。

- **遷移の境界で成り立つ事実。** TickBegin が行う変更は1つだけで、それは遷移の最初、つまり前の遷移が終わった状態に対して行われる。そこでは、遷移の途中では崩れる不変条件(I-5〜I-9)も成り立っている。`MovesAt` は状態の述語 B を引数に取り、TickBegin の3項目(init の開始、メッセージの取出し、Down の取出し)に B を前提として渡す。定理は「どの入力も B を保つ」ことを仮定に取る。B を自明な述語にしたものが `Moves` で、これまでの実例はそのまま使える。
- **startWorker の前提。** 「始まるのは、世代を持たないワーカーだけである」を、startWorker の項目の前提に加えた。モデルはこれを検査していないので、呼出しの経路から導く。単独の再起動では、直前に世代を終了している。部分木の再起動では、escalate の前半が部分木のワーカーをすべて終了しており、ワーカーの一覧に同じワーカーは2度現れない。I-8 の証明(`Uar/Down.antt`)が同じ事実を使っていたので、その補題を公開して使った。

**I-1 と I-11(`Uar/Bounds.antt` の `reachable-bounds`)。** 到達可能なすべての状態で、`seq ≤ SEQ_MAX`、`now ≤ TIME_MAX`、すべての w で `gen(w) ≤ GEN_MAX`、`|outbox| ≤ K_out` が成り立つ。`Moves` の最初の適用例である。使うのは、モデルが数える前に行う検査である。Advance の検査 `TIME_MAX − now < dt` は切り捨ての減算で書かれているので、「`now ≤ TIME_MAX` かつ `¬(TIME_MAX − now < dt)` なら `now + dt ≤ TIME_MAX`」を補題にした(`plus-fits`)。

**I-10(`Uar/Budget.antt` の `reachable-budget`)。** 到達可能なすべての状態で、すべての Supervisor s について `|history(s)| ≤ R(s)` であり、history の要素はすべて `now` 以下である。方針関数が Restart を返すのは窓の中の試行が R 未満のときだけである(`policy-restart`)。記録のときに窓の外の試行を捨てるので、記録後の長さは R 以下になる。R = 0 の Supervisor は一度も再起動せず、履歴は空のままである。

**S-1(`Uar/Later.antt` の `gen-never-lower` と `pid-never-again`)。** 状態の間の関係 `Later σ τ` を定義した。τ ではどのカウンタ(世代番号、`seq`、`now`)も σ より小さくなく、σ で Live でなかったワーカーが τ で Live なら世代番号は真に大きい。21種類の変更はどれも「後の状態」へ進み、`Later` は推移的なので、任意の入力列の前後の状態はこの関係にある(`run-later`)。初期状態からでなく、任意の状態から始めてよい。

ここから S-1 の2つの主張を導いた。どの入力列でも世代番号は減らない。ある状態で有効だった Pid が、ある入力列の後で無効なら、さらにどの入力列の後でも無効である。後者の証明は次のとおり。再び有効になったとすると、世代番号は最初と同じである。途中の状態で Live なら、番号が挟まれて同じになり、有効だったことになる。Live でなければ、そこから Live に戻るときに番号が真に増えるので、同じ番号には戻れない。

**I-2 と、I-3 の順序の部分(`Uar/Numbers.antt` の `reachable-numbered`)。** 到達可能なすべての状態で、次が成り立つ。

- mailbox のエントリと Pending の slot の通し番号は、すべて `seq` より小さい。
- 同じ通し番号が2か所に現れない。1つのワーカーの中でも(mailbox と slot、slot どうし)、ワーカーの間でも現れない。mailbox の中の重複は、次の順序から出る。
- mailbox の通し番号は、先頭から狭義に増加する。

根拠は単純である。新しい番号は `seq` から取り、取るたびに `seq` を1つ進める。したがって新しい番号は、すでにあるどの番号よりも大きい。それ以外の変更(メッセージの取出し、slot の引渡し、slot の上書き、世代の終了と開始)は、番号をそのまま残すか、取り除くだけである。証明では、1つのワーカーを書き換える変更について「書換え後の番号は、書換え前からそのワーカーにあったか、古い `seq` より小さくないかのどちらかである」ことだけを示せば、ワーカーの間の重複が無いことが出る形にまとめた(`point`)。

**S-2、S-3、S-4(`Uar/Began.antt` の `taken-once`、`taken-rising`、`none-after-exit`)。** どれも観測イベントの列についての性質である。任意の入力列、任意のスケジューラの下で、初期状態から得られる列について次を証明した。

- S-2(`Once`): ある StepBegan が取り出した通し番号を、それより後の StepBegan が取り出すことはない。
- S-3(`Rising`): ワーカー w の StepBegan が取り出した通し番号は、それより後の w の StepBegan が取り出す通し番号より真に小さい。世代は問わないので、世代を跨いでも成り立つ。
- S-4(`Closed`): `Exited(w, g, _)` より後に `StepBegan(w, g, _)` は無い。

列だけを見ていては証明できないので、列と状態を結ぶ言明と一緒に保つ。S-2 と S-3 については次の3つである(`Link`)。StepBegan が取り出した番号は `seq` より小さい。その番号はどのワーカーにも保留されていない。その番号は、同じワーカーにいま保留されているどの番号よりも小さい。3つ目が S-3 の核心で、次の2点から出る。

- nextEvent は、保留中の最小の通し番号を選ぶ。mailbox の先頭は mailbox の最小であり(I-3)、`least_slot` は watch している相手の slot のうち最小のものを返し、nextEvent はその2つの小さい方を取る(`msg-taken`、`slot-taken`、`least-low`)。`least_slot` が見るのは watch している相手の slot だけなので、「Pending の slot は watch している相手のものだけである」ことも一緒に保つ。
- 後から与えられる番号は `seq` 以上なので、すでに取り出されたどの番号よりも大きい。

S-4 については次の2つである(`Past`)。Exited に現れた世代番号は、そのワーカーのいまの世代番号以下である。ワーカーが Live なら真に小さい。step が始まるのは Live な世代だけなので、Exited に現れた世代の step は始まらない。

これらは I-2 と I-3 の順序(`Numbered`)を使う。`Uar/Moves.antt` の上では、性質を組にして一緒に保てば、ある性質の証明の中で別の性質を使える。

**S-6(`Uar/Exits.antt` の `down-names-last`)。** 任意の入力列、任意のスケジューラの下で、`StepBegan(v, _, Down(_, x, g, r))` が現れるとき、それより前の列で x の最後の Exited は `Exited(x, g, r)` である(`Named`)。「それより前に Exited(x, g, r) があり、それが x についての最後の Exited である」をまとめて「最後の Exited が (g, r) である」(`LastExit`)と述べた。

証明は2つの事実をつなぐ。

- 状態が記録している x の最後の終了(`lastReason` と、世代番号から決まる `lastTerminated`)は、観測イベントの列の中の x の最後の Exited と一致する(`Recent`)。これは20種類の変更のどれでも保たれる。世代の終了は、状態の記録と Exited を同時に書く。世代の開始は、世代番号を1つ進めて Live にするので、`lastTerminated` は変わらない。ここで「始まるのは世代を持たないワーカーだけ」を使う。
- Pending の slot の内容は、状態が記録している対象の最後の終了と一致する(I-8)。これは遷移の境界でだけ成り立つ。世代の終了から監視者への通知までの間、slot の内容は1つ古い。TickBegin が Down を取り出すのは境界なので、I-8 を使える。

Pid の runtime 識別子は Runtime の存続期間を通じて同じなので、有効性はワーカーと世代番号だけで述べた。

数の順序についての事実は、`Uar/Cases.antt` の補題にまとめた(推移律、反対称律、`n ≤ m ∧ n ≠ m ⇒ n < m`、`a ≤ a + d` など10個)。上の4つの証明は、自然数の構造に直接は触れず、この補題だけを使う。

**S-7(`Uar/Restarts.antt` の `start_worker-fresh`)。** startWorker は、Runtime が停止しておらず世代番号が枯渇していなければ、`Restarted(x, g)` を1つ書き、同じ変更で x の世代 g を Created、mailbox は空、slot はすべて Empty にする(`Fresh`)。g は直前の世代番号の次である。

「直後」は、この変更の直後として述べた。観測イベントの列の言葉で「`Restarted(x, g)` が最後のイベントである状態では」と述べると成り立たない。再起動で終わった遷移の次に Inject が来ると、観測イベントを増やさずに mailbox にメッセージが入るからである。`Restarted` を書く変更が startWorker だけであることは、`Uar/Moves.antt` の一覧から読める。

**S-9(`Uar/Restarts.antt` の `decided-not-shutdown`)。** 任意の入力列、任意のスケジューラの下で、ワーカー x についての `Decided` が現れるとき、それより前の列で x の最後の Exited の理由は Shutdown でない(`Fair`)。decide がワーカーについて呼ばれるのは、その直前に終了した世代についてであるから、これは「Shutdown で終了した世代に対して decide は呼ばれない」を述べている。

証明のために、`Uar/Moves.antt` の `Decided` を書く変更(`judged` と `noted`。S-8 の項を参照)に前提を足した(`Cause`)。ワーカーについて方針を問うときは、状態がそのワーカーの最後の終了理由 r を記録しており、世代は無く、r は Shutdown でない。Supervisor について問うときは、理由は RestartLimit である。モデルがワーカーについて decide を呼ぶのは terminate の中だけで、理由は Normal か Failed である。terminate は終了理由を記録してから notify を行う。notify が世代の無いワーカーの記録を変えないことは、I-9 の証明で示してあった(`Mild`)。状態の記録と観測イベントの列の対応は S-6 のもの(`Recent`)を使う。

**S-10(`Uar/Renewed.antt` の `exited-renewed`)。** 任意の状態 σ、任意のスケジューラ、任意の入力1つについて、その遷移の観測イベントに `SupExited(s)` があり(`Fell`)、subtree(s) のワーカー x が遷移の後で Live なら、x の世代番号は σ でのものより真に大きい。σ が初期状態から到達できることは仮定していない。前提は `WellFormed` だけである。

根拠は次のとおりである。escalate は、部分木の Supervisor を落とす前に、部分木の Live なワーカーをすべて終了させる(I-9 の証明で示したもの。`Uar/Subtree.antt` の `told-dead`)。したがって、同じ遷移の中でその後に Live である部分木のワーカーは、その間に startWorker で始まったものであり、startWorker は世代番号を1つ進める。世代番号を減らす変更は無い。

証明は、1つの遷移の観測イベントだけを相手にして、20種類の変更を追う(`rose-moves`)。追う性質は、各ワーカー x について「世代番号は遷移の前のもの以上である。この遷移で x を部分木に含む Supervisor の SupExited が出ていて、x が Live なら、真に大きい」である。遷移の前の観測列を空として `Uar/Moves.antt` の定理を使うので、「この遷移の中で」は観測列の言葉でそのまま述べられる。

このために、`Uar/Moves.antt` の `SupExited` を書く変更(`lowered`)に前提を足した。その時点で、部分木のワーカーはどれも Live でない。既存の性質の証明は、この前提を使わないので、引数が1つ増えただけである。

**S-5(`Uar/Pending.antt` の `set-by-exit` と `emptied-by`)。** どちらも、任意の状態 σ、任意のスケジューラ、任意の入力1つについての定理である。σ が初期状態から到達できることは仮定していない。前提は `WellFormed` だけである。監視者 v が対象 x について持つ slot を `slot_of` と書く。世代の無いワーカーの slot は Empty として扱う。

- **前半(`set-by-exit`)。** σ で slot が Pending でなく、遷移の後で `Pending(s, g, r)` であるなら、その遷移の観測イベントに `Exited(x, g, r)` がある。世代と理由まで一致する。
- **後半(`emptied-by`)。** σ で slot が `Pending(s, …)` であり、遷移の後で Pending でないなら、その遷移の観測イベントに、v の σ での世代の `StepBegan(v, _, Down(s, x, …))` があるか(`Handed`)、v のその世代の `Exited` がある(`Left`)。

それぞれ、より強い形から出る。`pending-exited`: 遷移の後で `Pending(s, g, r)` である slot は、σ でも同じ内容であったか、その遷移の観測イベントに `Exited(x, g, r)` がある。上書き(通し番号はそのままで世代と理由が替わる)もこれに含まれる。`pending-fate`: σ で通し番号 s の Pending であった slot は、遷移の後も通し番号 s の Pending であって v の世代番号が同じであるか、引き渡されたか、v の世代が終了した。

証明は、1つの遷移の観測イベントだけを相手にして、20種類の変更を追う(`fair-moves`)。S-10 と同じく、遷移の前の観測列を空として `Uar/Moves.antt` の定理を使う。slot を書く変更は4つしかない。notify による設定と上書き、TickBegin による引渡し、世代の終了、そして startWorker(新しい世代の slot はすべて Empty)である。startWorker の対象には世代が無いので、その slot は既に Empty として扱われている。

このために、`Uar/Moves.antt` の slot を書く2つの変更(`slot_set` と `slot_kept`)に前提を足した。そこまでの観測列に `Exited(x, g, r)` がある(`Among`)。モデルが notify を呼ぶのは2か所である。terminate は endGeneration の直後に、終了した世代番号と理由で呼ぶ。escalate は、部分木の Live なワーカーをすべて終了させてから、その1つずつについて呼ぶ。後者では、終了させたワーカーのそれぞれについて `Exited` が観測列にあること(`end_each-said`)、endGeneration と notify が世代番号を変えないこと、notify と halt が観測列に足すだけであること(`notify-keeps`)を示した。既存の性質の証明は、この前提を使わないので、引数が1つ増えただけである。

**S-8(`Uar/Window.antt` の `window-budget`、`period-ends`、`stopped-final`)。** S-8 は「稼働期間」と「時刻」で述べてある。どちらも観測イベントには書かれていないので、観測列から読める形に述べ直して証明した。述べ直しは次の3つの定義である。

- **時刻付きの観測列(`timed`)。** 入力列を初期状態から実行し、各遷移の観測イベントに、その遷移が始まったときの `now` を付けて並べる。時刻を外すと `run` の観測列に一致する(`timed-run`)。
- **試行の集計(`tally s`)。** 時刻付きの観測列を先頭から読み、`Decided(s, _, Restart)` の時刻を列に加える。`SupExited(t)`(t は s か s の祖先)と `RuntimeStopped` で列を空にする。
- **窓(`within t w`)。** 時刻の列のうち `(t − w, t]` にあるもの。x ≤ t かつ t − x < w である。

**前半(`window-budget`)。** 任意のスケジューラ、初期状態からの任意の入力列、その時刻付きの観測列の任意の先頭部分 `tr`、任意の Supervisor s、任意の時刻 t について、`tally s tr` のうち `(t − W(s), t]` にあるものは R(s) 個以下である。前提は `WellFormed` だけである。

- 先頭部分は遷移の途中で切ってよい。中断した試行は、同じ遷移の `RuntimeStopped` で集計が空になる前に数えられている。
- t は任意である。現在の時刻より前でも後でもよい。
- W(s) ≥ 1 は仮定していない。W(s) = 0 なら窓は空で、方針関数は R(s) ≥ 1 のかぎり再起動を許し続ける。定理は成り立つが、何も制限しない。

**稼働期間との対応。** S-8 の稼働期間は「`up(s)` が真であり続け、s または祖先の SupRestarted が現れない極大の区間」である。`tally s` が忘れるのは `SupExited(t)`(t は s か祖先)と `RuntimeStopped` で、この2つは稼働期間を終わらせる変更の観測イベントである。したがって `tally s` は、進行中の稼働期間の試行をすべて含む。稼働期間の外の試行や、SupExited を伴わない SupRestarted の前の試行があれば、それも含むので、定理は S-8 より弱くならない。この対応のうち、定理として示したのは次の2つである。

- `period-ends`: 任意の状態 σ と入力1つについて、σ で `up(s)` が真なら、遷移の後も真であるか、その遷移の観測イベントに上の2つのどちらかがある。
- `lowered-down` と `halted-down`: その2つを書く変更(`lower` と `halt`)の後、`up(s)` は偽である。

「集計が忘れる位置が、`up(s)` が偽になる位置と同じである」ことは、`Uar/Moves.antt` の `lowered` と `halted` が、状態の変更と観測イベントを1つの変更として持つことから読む。観測列の位置についての定理としては述べていない。

**後半(`stopped-final`)。** 任意のスケジューラ、初期状態からの任意の入力列について、観測列の `RuntimeStopped` より後に `Decided` は無い。中断した試行は、同じ遷移で `RuntimeStopped(CounterExhausted)` が続く試行である(§4.6)。2つあれば、後の方の `Decided` は前の方の `RuntimeStopped` より後にあることになる。「高々1回」はこの1段の推論で出る。中断の回数を数える関数は定義していない。

**証明。** 状態の `history(s)` と `tally s` は、状態の時刻での窓の中で一致する(`Paced`)。20種類の変更がこれを保つ(`held-moves`)。試行を記録する変更は、方針関数が Restart を返したときだけ起こり、そのとき窓の中の履歴は R(s) 個未満である(I-10 の `policy-restart`)。それより後の時刻 t で終わる窓は、方針関数の窓より多くを含まない(`within-recent`)。時刻は戻らないからである。t が試行の時刻より前なら、その試行は窓に入らない。

**集計が空でないことの確認(`Uar/Example.antt` の `scenario-tally-is` と `scenario-tally-end`)。** 定理は「集計が R 個以下」と述べるので、集計が何も数えていなければ空虚に成り立つ。§1.2 のシナリオ(R = 1、W = 5)で評価した。最初の9入力の後、根の集計は `[0]` である(時刻 0 の再起動の試行)。実行の終わりでは、`RuntimeStopped` の後なので空である。

このために変えたものが2つある。

- `Uar/Moves.antt` の `judged` と `noted`。これまで、`Decided` を書く変更と、履歴に試行を記録する変更は別であった。その間の状態では、観測列には試行があり履歴には無いので、履歴と観測列を結ぶ性質は保てない。そこで、方針関数が Restart を返した場合の観測と記録を1つの変更(`noted`)にし、`judged` は Restart 以外の場合だけを扱うようにした。両方に「Runtime は停止していない」の前提を足した。後半の証明はこれを使う。既存の12個のモジュールの証明は、項目の形を合わせただけである。
- `Uar/Outputs.antt` の `apply-now`。Advance 以外の入力は `now` を変えない。I-12 のために Step の定義を一通り辿った補題群(`…-outs`)を、時刻も含む形(`…-kept`)に広げて得た。1つの遷移の中で時刻が動かないので、遷移が始まったときの時刻を、その遷移の試行の時刻として使える。Advance は観測イベントを出さずに時刻を進めるか、時刻を変えないかのどちらかで、これは `do_advance` の定義から直接示した。

**ホスト操作と整形式な入力列(`Uar/Host.antt` の `reachable-taken` と `reachable-rest`)。** ホスト操作は、`tick` と、ホスト入力1つ(advance、inject、drain、shutdown)である。`tick` は、その tick でアクターが何をするかを引数に持つ(`Actors`)。init に対しては結果(InitOk か InitErr)を、step に対しては、渡されたワーカー、状態、イベントに応じた ctx 呼出しの列と結果(Next、Stop、Fail)を返す関数である。tick ごとに別の `Actors` を与えられるので、アクターの振る舞いについては何も仮定していない。

操作が表す入力の列は、状態に依存する(`inputs`)。TickBegin の内部出力が StartInit なら TickEnd が1つ続き、StartStep なら ctx 呼出しと TickEnd が続き、NoStep なら何も続かない。整形式な入力列は、操作の列をこうして展開したもの(`flatten`)として定義した。操作の列の実行(`play`)は、展開した入力列の実行(`run`)に等しい(`play-run`)。したがって、任意の入力列について証明した不変条件は、任意の操作の列の後でも成り立つ(`played`)。

証明したのは次の2つである。初期状態から、任意のスケジューラ、任意の操作の列、任意のアクターの振る舞いについて成り立つ。前提は `WellFormed` だけである。

- 展開した入力のどれも、Invalid と答えられない(`reachable-taken`)。
- どの操作の後でも、Runtime は step の間にある(`reachable-rest`)。`running = None` で、Stopping でない。

ホスト向けの出力も定義した(`answer`)。`tick` は、終了時に Stopped なら Stopped、そうでなく init か step を実行したなら Progress、そうでなければ Idle を返す(§3.3 の規則)。

証明の途中で、モデルについて次のことを確かめた。

- init を始めた `tick` の TickEnd が受理されることは、I-7 から出る。Stopping の間は init の結果を受け取らないが、init の実行中に Stopping になることはない。
- step の中でカウンタが尽きて Stopping になっても、その後の ctx 呼出しと TickEnd は Invalid にならない。送信は Stopped(m) として返り、TickEnd は結果を記録してから halt する。
- モデルの `shutdown` の出力には、終了時に Stopped でない場合の枝(Invalid)がある。この枝には到達しない。halt の後の phase は必ず Stopped である。

逆向きは証明していない。つまり「どの入力も Invalid と答えられない入力列は、ある操作の列の展開である」は示していない。以後の定理は操作の列について述べるので、いまのところ使う場面がない。

**S-11(`Uar/Drained.antt` の `drained-is-collected`、`Uar/Outputs.antt` の `reachable-returned`)。** 初期状態から、任意のスケジューラ、任意の操作の列について、ホストが受け取った答えのうち Drained が運んだ出力の列を順に連結したもの(`collected (answers …)`)は、その後の状態の `drained` に等しい。Drained 以外の答えは出力を運ばない(`handed`)。前提は無い。`WellFormed` も使わない。

`reachable-returned` は同じことを、操作の列ではなく任意の入力列について述べる。整形式でない入力列も含む。step の実行中の Drain は Invalid と答えられ、`drained` を変えず、出力も運ばない。

根拠は2つである。`drained` に加えるのは Drain だけで、Drain は加えた列をそのまま答えにする(`do_drain-drawn`)。それ以外のホスト入力と step の入力は `drained` を変えず、答えは出力を運ばない。前者は I-12 の証明で示した「3つの列を変えない」という補題(`…-outs`)を使った。`tick` については、その入力がすべて step の入力であることを使う(`reply-quiet`)。

**BW-1(`Uar/Waiting.antt` の `bw1`)。** スケジューラはキューの先頭を取るものとする(`pick = front`)。初期状態から任意のホスト操作の列 `before` を行った後の状態で、キューが `pre ++ w ∷ post` であるとする。続く操作の列 `ops` について、最初の操作の前と各操作の後で世代 (w, g) が Live であり(`Throughout`)、`ops` が `length pre` より多くの `tick` を含むなら、`ops` の最初の `length pre + 1` 回の `tick` のどれかで、キューの先頭が w である(`Picks`)。そのとき TickBegin は init か step を始める(`round_robin-begins`)。始まるのが w のものであることは `begin_pick` の定義から読めるが、定理としては述べていない。

文書の述べ方との違いは3点ある。

- (A1) は仮定していない。step の間では Stopping でなく(I-5)、キューにワーカーがあれば Stopped でもない(I-7)。したがって (A1) は、(A2) と「w がキューにある」から出る。
- (A2) を求めるのは操作の境目だけである。操作の途中で (w, g) が終了して再起動された場合は、世代番号が進むので、境目で (A2) が破れる。
- 「位置 k にある」は「w より前に高々 k 個」(`Within`)として使う。`pre ++ w ∷ post` はその特別な場合である。

`waits` は同じことを、初期状態から到達したとは限らない状態について述べる。必要なのは、step の間にあること(`Calm`)と I-6 である。

証明は、w のキュー上の位置を20種類の変更すべてについて追う(`wait-moves`)。追う性質は「w の世代番号は g 以上である。世代番号が g で世代が Live なら、w はキューにあり、前に高々 m 個しかない」である。enqueue は末尾に加える。他のワーカーの remove は、w を後ろへ動かさない。w 自身が除かれるのは、w の世代が終了するときと、TickBegin が w を取るときである。前者では世代が無くなり、再起動されても世代番号は g より大きい。後者は「先頭が w でない」という前提(`Free`)で除いた。この前提は TickBegin の変更にだけ渡る(`MovesAt` の `B`)。

上界 m の動きは2通りある。TickBegin が w でない先頭を取ると、w は1つ前へ進む(m+1 から m)。それ以外の入力では m のままである。後者のために、`Uar/Moves.antt` に「TickBegin 以外の入力は `B` を必要としない」という補題(`apply-moves-past`、`run-moves-past`)を足した。`tick` の残りの入力(ctx 呼出しと TickEnd)と、`tick` 以外のホスト操作は、これで扱う。

TickBegin が実際に step を始めることは、I-6 と TickBegin の性質から出る。先頭のワーカーは実行待ちなので、TickBegin が何もせずに戻ることはない。

**BW-2(`Uar/Handing.antt` の `bw2`)。** スケジューラはキューの先頭を取るものとする。初期状態から任意のホスト操作の列 `before` を行った後の状態で、通し番号 s が w の世代の保留イベントの番号であり(`Has`。mailbox のメッセージか、Pending の slot)、その世代の保留イベントのうち番号が s より小さいものが高々 j 個であるとする(`rank` が j 以下)。続く操作の列 `ops` について、最初の操作の前と各操作の後で世代 (w, g) が Live であり(`Throughout`)、`ops` の `tick` のうち w の step を始めるものが j 回より多いなら(`wsteps`)、そのうち最初の j+1 回のどれかが始めた step が s を取る(`Hands`)。

「s を取る」は、その `tick` の後の観測列に、通し番号 s を持つ w の StepBegan があること(`Began`)として述べた。s は `before` の後で保留中なので、それより前の step が s を取ったことはない(`Link` の `gone`)。

文書の述べ方との違いは4点ある。

- 文書は「s より小さいものがちょうど j 個」に対して「j+1 回目の step」と言う。証明したのは上界で、「高々 j 個」に対して「最初の j+1 回のどれか」である。ちょうど j 個のときに j+1 回目より前には渡されないこと(下界)は証明していない。
- (A1) は仮定していない。(A2) を求めるのは操作の境目だけである。どちらも BW-1 と同じである。
- w の step は、TickBegin が `StartStep(w, …)` と答えた `tick` として数える(`starts`)。init は数えない。その step が世代 g のものであることは、(A2) から出る。
- 文書の注記「e が Pending の slot である場合、引き渡される Down の内容は、引渡しの時点の slot の内容である」は、この定理には入っていない。定理が述べるのは通し番号の引渡しである。

`hands` は同じことを、初期状態から到達したとは限らない状態について述べる。必要なのは、step の間にあること(`Calm`)と、始まった step と状態の関係(`Link`、S-2 と S-3 の証明で使ったもの)である。

`rank` は、mailbox のメッセージのうち通し番号が s より小さいものの数と、`workers` の各ワーカーについての slot のうち Pending で通し番号が s より小さいものの数の和である。どのワーカーも `workers` にちょうど1回現れる(`WellFormed` の `every_worker`)ので、slot は1回ずつ数えられる。

証明は、この数を20種類の変更すべてについて追う(`track-moves`)。追う性質は「w の世代番号は g 以上である。世代番号が g で世代が Live なら、w の step がすでに s を取ったか、s が保留中で、s より小さい保留中の番号が m 個未満である」で、`Link` と合わせて保つ。根拠は次のとおりである。

- 新しい通し番号は `seq` から取る。s は保留中なので `seq` より小さい(I-2)。したがって deliver と notify は、s より小さい番号を増やさない。slot の上書きは番号を変えない。
- TickBegin が w の step を始めるとき、取り出す番号は s であるか、s より小さい。nextEvent は保留中の最小の番号を取るからである(`Uar/Began.antt` の `msg-stays` と `down-stays`)。後者の場合、数は1つ減る。
- 世代の終了と再起動は、BW-1 と同じく世代番号で扱う。

上界 m の動きは2通りあり、BW-1 と同じ形で扱った。w の step を始める TickBegin では m+1 から m になる。それ以外の入力では m のままである。どちらであるかは TickBegin の出力で分ける。出力が `StartStep(w, …)` なら、キューの先頭は w で、その stage は Created でない(`starts-found`)。これを TickBegin の変更に渡す(`MovesAt` の `B`、ここでは `Turn`)。

BW-1 と違い、I-6 は使わない。数えるのは実際に始まった step だからである。

**BW-3(`Uar/Delivery.antt` の `bw3`)。** スケジューラはキューの先頭を取るものとする。初期状態から任意のホスト操作の列 `before` を行った後の状態で、キューが `pre ++ w ∷ post` であり、通し番号 s が w の世代の保留イベントの番号で、その世代の保留イベントのうち番号が s より小さいものが高々 j 個であるとする。c は、その状態で w の stage が Created なら 1、そうでなければ 0 とする(`flag (is_new …)`)。n はワーカーの総数(`length S.workers`)、k は `length pre` とし、N = (k + 1) + (j + c) · n とする。続く操作の列 `ops` について、最初の操作の前と各操作の後で世代 (w, g) が Live であり、`ops` が N 回以上の `tick` を含むなら、最初の N 回の `tick` のどれかの後の観測列に、通し番号 s を持つ w の StepBegan がある(`Gets`)。

定理の式では、N − 1 を `length S.workers * (j + c) + length pre` と書き、「`ops` の `tick` はこれより多い」「最初の N 回」をこの数で述べている。乗算と加算は標準ライブラリのものである。

文書の述べ方との違いは BW-1、BW-2 と同じである。「高々 j 個」に対する上界であること、(A1) を仮定しないこと、(A2) を操作の境目だけで求めることの3点である。

証明は、操作の列に沿って2つの数を追う(`gets`)。p は、キューで w の前にあるワーカーの数の上界である。r は、s を取る `tick` より前に、w を先頭に見つける `tick` があと何回あり得るかの上界である。Created の世代では、そのうち1回が init に使われる。残りの `tick` が p + r · n より多ければ足りる。

- ホスト操作では、p も r も変わらない。
- 先頭が w でない `tick` では、p が1つ減る(BW-1 の `tick-wait`)。r は変わらない(BW-2 の `other`)。
- 先頭が w である `tick` では、r が1つ減る。r が 0 なら、この `tick` の後の観測列には s を取った step がある。世代が Created なら init が始まり、s より小さい番号は増えない。そうでなければ w の step が始まり(`head-starts`。w は実行待ちなので、I-6 から出る)、s か、s より小さい番号を取る(BW-2 の `stepped`)。s を取らなかった場合、`tick` の後も s は保留中なので w は実行待ちで、キューにちょうど1回ある(I-6)。キューは同じワーカーを2回含まないので、長さは n 以下で、w の前にあるワーカーは n − 1 個以下である(`queued`)。次の p は n − 1 になる。

このために加えた補題は3種類ある。

- **Created に戻らないこと(`seen-moves`)。** 世代番号が g のままなら、init を始めた世代が Created に戻ることはない。また、先頭に w を見つけた TickBegin の後、w の世代は Created でない。20種類の変更すべてについて追う1つの性質に、TickBegin の前後で切り替わる真偽値を持たせ、この2つを同じ証明から得た。
- **キューの長さ(`short`)。** どのワーカーも高々1回しか現れない列は、どのワーカーもちょうど1回現れる列より長くない。`workers` の各ワーカーがキューに現れる回数の和を2通りに数えて示した。帰納法と加算の交換・結合だけを使う。
- **位置(`within-last`)。** 長さが m + 1 以下の列に現れるワーカーの前には、高々 m 個しかない。

`delivers` は同じことを、初期状態から到達したとは限らない状態について述べる。必要なのは `Calm`、I-6(`Queued`)、`Link` である。ワーカーの総数が 1 以上であることは、w が `workers` に現れることから出る。

**実行キューの補題(`Uar/Queue.antt`)。** 判定可能な等号を持つ任意のワーカー型について証明した。Phase 0 の項目7で未確認として残した「ワーカーを固定しない証明の書きやすさ」は、この範囲では問題がなかった。

- `enqueue` は、キューに無かったワーカーをちょうど1回入れ、すでにあるワーカーの回数を変えず、他のワーカーの回数も変えない。
- `enqueue` は末尾に加えるので、あるワーカーより前に並ぶワーカーの列を変えない(BW-1 の準備)。
- `remove` は、対象のワーカーを0回にし、他のワーカーの回数を変えない。
- 「w がキューにあり、前に高々 n 個しかない」(`Within`)は、`enqueue` で保たれ、他のワーカーの `remove` でも保たれる。先頭にある別のワーカーを `remove` すると、n は1つ減る(BW-1 で使う)。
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

1つ目の実行は、ホスト操作の列としても書いた(`scenario-ops`)。

| 定理 | 確かめたこと |
| --- | --- |
| `scenario-ops-inputs` | 12個の操作を展開すると、1つ目の実行の入力列(22個)にちょうど一致する。どの `tick` にいくつの入力が続くかは、状態から計算される |
| `scenario-answers-is` | ホストが受け取る結果の列。根が再起動を諦めた `tick` は、その理由で Stopped を返す。その後の `drain` は出力を返し、`shutdown` は最初の停止理由を返す |
| `quiet-answers-is` | 実行待ちのワーカーが無いときの `tick` は Idle を返す。停止後の `tick` は Stopped を返す |

2段のツリーでも実行した(`Uar/Nested.antt`)。根 `top` の下にワーカー `wa` と Supervisor `mid` があり、`mid` の下にワーカー `wb` と `wc` がある。`wa` は `wc` を watch する。どの Supervisor も、5 の窓の中で再起動を1回まで許す。このツリーが `WellFormed` を満たすことを `spec-wf` で示した。`chain` の、祖先の列が空でない場合の実例になる。

| 定理 | 確かめたこと |
| --- | --- |
| `opening-log-is` | `mid` が再起動を諦めると、まず `mid` の部分木が終了し、次に親の `top` が、理由 RestartLimit で `mid` について判断する。`top` は部分木を再起動する。部分木のワーカーは宣言順に、それぞれ新しい世代で始まる。部分木の外の `wa` は再起動されない |
| `opening-mid-up`、`opening-mid-history`、`opening-top-history` | 再起動された `mid` は稼働中で、履歴は空である。試行は `top` の履歴に残る |
| `opening-down` | 評価ではなく、I-8 の定理の適用である。`wa` が `wc` の Down(世代 0、Shutdown)を持っていることだけを評価で確かめ、そこから「`wc` の最後の終了は世代 0、理由 Shutdown である」を定理で導く。`wc` の状態は見ない |
| `nested-log-is` | `wa` は `wc` の Down を、終了した世代と理由 Shutdown とともに受け取る。再起動後の `wb` の最初の失敗には、`mid` が再起動で応じる(履歴が空から始まるため)。`mid` が再び諦めると、`top` には再起動の余りが無く、エスカレーションは根に達して Runtime が止まる |
| `rootfail-log-is` | 根が諦めるとき、部分木のワーカーは宣言の逆順に終了する。観測される SupExited は根のものだけである |

期待する観測イベントの列は、Core Semantics から手で導いて書いた。モデルの計算結果を写したものではない。3つの列とも、書き直すことなく受理された。

この評価は、I-9 の証明と同じ手続き(`climb`、`kill_subtree`、`start_subtree`)を通る。証明は「落ちた Supervisor の下に何も残らない」ことを示すが、「正しいワーカーを、正しい順序で終了させ、再起動する」ことは示さない。後者をこの評価が確かめる。

### 1.3 成功が空虚でないことの確認

- **遅いカーネルでの再検査。** `reachable-inv`(I-5 と I-7)、`reachable-queued`(I-6)、`tick_begin-begins`、`reachable-good`(I-4 と I-3 の容量)、`reachable-told`(I-8)、`reachable-tidy`(I-9)、`reachable-balanced`(I-12)、`reachable-taken`(ホスト操作)、`reachable-moves`、`reachable-bounds`(I-1 と I-11)、`reachable-budget`(I-10)、`pid-never-again`(S-1)、`reachable-numbered`(I-2 と I-3 の順序)、`reachable-link`(S-2 と S-3)、`none-after-exit`(S-4)、`down-names-last`(S-6)、`start_worker-fresh`(S-7)、`decided-not-shutdown`(S-9)、`exited-renewed`(S-10)、`set-by-exit` と `emptied-by`(S-5)、`timed-run`、`window-budget`、`period-ends`、`stopped-final`(S-8)、`bw1`(BW-1)、`bw2`(BW-2)、`bw3`(BW-3)、`reachable-returned` と `drained-is-collected`(S-11)、`Queue` の補題2つ、`scenario-log-is`、`scenario-answers-is`、`coalesce-down`、`nested-log-is` が `passed`。公理なし、ネイティブコードに依存した項目は 0。
- **変異テスト。** モデルを1か所だけ壊した写しを作り、AnTT が拒否することを確かめる(`tests/negative/antt/mutants.sh`)。モデルに対する変異は70通り、定理を述べる定義と仮定、および証明の中の定義に対する変異は18通りで、すべて拒否された。
  - 評価が見つけるもの: Down をメッセージより先に渡す、再起動の予算を無視する、再起動の試行を履歴に残さない、slot の上書きで通し番号を取り直す、Down に誤った世代を入れる。
  - 2段のツリーでの評価が見つけるもの: 部分木の再起動で、部分木の外のワーカーも始める(`opening-log-is`)、エスカレーションで、部分木の外のワーカーも終了させる(`opening-log-is`)、部分木を宣言順に終了させる(`rootfail-log-is`)、部分木を落とすときに履歴を残す(`opening-mid-history`)。
  - I-12 の証明が見つけるもの: emit が受理の記録を残さない(`ctx_emit-balanced`)、drain が Outbox を空にしない(`do_drain-balanced`)、halt が Outbox を消す(`halt-kept`)。括弧の中は、拒否されることを検査している宣言である。プロジェクトのどこかが拒否されるだけでは合格にしない。
  - I-5 と I-7 の証明が見つけるもの: halt がキューを空にしない(`halt-calm`)、Inject がカウンタ枯渇の後に halt しない(`do_inject-inv`)、TickBegin が `running` を設定しない(`begin_life-inv`)、TickEnd が stage を Ready に戻さない(`settle_life-quiet`)。
  - I-6 の証明が見つけるもの: 世代の終了でキューから除かない(`end_generation-queued`)、TickBegin でキューから除かない(`begin_life-queued`)、メッセージの受理で起こさない(`deliver_live-queued`)、Down の通知で起こさない(`notify_slot-queued`)、保留イベントが無いのにキューへ戻す(`settle_life-queued`)。
  - TickBegin の性質の証明が見つけるもの: mailbox が空のとき、Pending の Down を取り出さない(`begin_next-begins`)。
  - I-3 と I-4 の証明が見つけるもの: 満杯の検査をしない(`deliver_live-each`)、取り出したメッセージを mailbox に残す(`begin_ready-each`)。
  - I-9 の証明が見つけるもの: 部分木を落とすときに履歴を残す(`lower-in-history`)、halt が Supervisor を落とさない(`halt-tidy`)、エスカレーションの再起動を、落とした Supervisor 自身に記録させる(`climb-tidy`)、エスカレーションが部分木のワーカーを終了させない(`kill_subtree-tidy`)、部分木ではなく祖先を稼働中に戻す(`raise-in`)。
  - I-8 の証明が見つけるもの: 世代の終了で理由を記録しない(`ended-last`)、watch していない相手の終了を通知する(`notify_one-told`)、再起動で世代番号を進めない(`start_worker-told`)、slot の上書きで古い世代と理由を残す(`notify_slot-told`)。
  - ホスト操作の証明が見つけるもの: 停止後の TickBegin を Invalid にする(`tick_begin-begun`)、Stopping の間の TickEnd を受け取らない(`allowed-running`)、Outbox が満杯のときの emit を Invalid にする(`ctx_emit-mid`)、`shutdown` が停止理由を返さない(`shut_out-valid`)、`tick` が init を step の結果で終える(`init_result-is`)、`tick` が ctx 呼出しの前に TickEnd を送る(`body-taken`)。
  - ホスト向け出力の評価が見つけるもの: 停止した `tick` が Progress を返す(`scenario-answers-is`)、何も実行しなかった `tick` が Progress を返す(`quiet-answers-is`)。
  - I-1 と I-11 の証明が見つけるもの(いずれも `bounds-moves`): 通し番号を上限の1つ先まで取る、世代番号を上限の1つ先まで進める、Advance の検査が現在の時刻を見ない、Outbox が容量より1つ多く受理する。
  - S-1 の証明が見つけるもの: 再起動で世代番号を進めない(`later-moves`)。
  - I-10 の証明が見つけるもの: 窓の中の試行が R 回あっても再起動する(`policy-restart`)、記録のときに窓の外の試行を捨てない(`noted-budget`)。
  - I-2 と I-3 の順序の証明が見つけるもの(いずれも `numbered-moves`): メッセージに番号を与えて `seq` を進めない、slot に番号を与えて `seq` を進めない、slot の上書きで `seq` を進めずに新しい番号を取る、メッセージを mailbox の先頭に入れる。
  - S-2 と S-3 の証明が見つけるもの: mailbox の先頭と slot のうち通し番号の大きい方を先に取る(`msg-taken`)、slot のうち通し番号の最も大きいものを選ぶ(`better-rest`)、取り出したのとは別の通し番号を StepBegan に載せる(`link-moves`)。
  - S-4 の証明が見つけるもの: Exited に次の世代の番号を載せる(`past-ended`)。
  - S-6 の証明が見つけるもの: StepBegan の Down に次の世代の番号を載せる(`down-recent`)。
  - S-10 の証明が見つけるもの: 再起動が世代番号を進めない(`rose-moves`)。定理を述べる定義に対するものが1つある: SupRestarted を SupExited として数える(`rose-moves`)。
  - S-5 のために `Uar/Moves.antt` に足した前提が見つけるもの: terminate が、終了したのとは別の世代番号で notify を呼ぶ(`terminate-at`)、escalate が Shutdown でない理由で notify を呼ぶ(`notify_all-at`)。定理の主張に対するものが2つある: slot が持つのは次の世代の終了であるとする(`pending-exited`)、Pending の slot が Empty に戻るのは引渡しだけであるとする(`pending-fate`)。
  - S-8 の証明が見つけるもの: 再起動の試行を履歴に記録しない(`marked-mine`)、方針関数の窓を W より1短くする(`within-recent`)。定理を述べる定義と主張に対するものが5つある: 集計が試行を数えない(`scenario-tally-is`。下の評価が拒否する)、集計を稼働期間を跨いで持ち越す(`held-moves`)、窓の中の試行を R 個未満とする(`window-budget`)、稼働期間が終わるのは Runtime の停止だけであるとする(`lowered-up`)、`Exited` より後に `Decided` は無いとする(`closing-moves`)。
  - S-11 の証明が見つけるもの: Drain が空の列を答える(`do_drain-drawn`)、Drain がそれまでの `drained` を捨てる(`do_drain-drawn`)。定理を述べる定義に対するものが1つある: 答えの列を逆順に連結する(`play-drawn`)。
  - S-7 の証明が見つけるもの: 再起動したワーカーを Created 以外の stage にする(`start_worker-fresh`)。
  - S-9 の証明が見つけるもの: StopSelf の世代を Shutdown として terminate に渡す(`end_active-at`)。
  - BW-1 の証明が見つけるもの: 起こされたワーカーをキューの先頭に入れる(`within-wake`)、`enqueue` が先頭に加える(`within-add_if`)。
  - BW-2 の証明が見つけるもの。この5つはモデルではなく、定理を述べる定義と仮定を変える: どのワーカーの step も w の step として数える(`starts-slot`)、init を step として数える(`starts-life`)、s より小さい番号を数えるときに slot を除く(`kept-down`)、mailbox を除く(`kept-msg`)、step の回数の仮定を1回分弱める(`bw2`)。
  - BW-3 の証明が見つけるもの。この4つもモデルを変えない: `tick` の回数の仮定を1回分弱める(`delivers`)、N から c を除く(`delivers`)、Initializing の世代を「init を始めていない」ものとして扱う(`seen-moves`)、証明の中で 1 巡を n − 1 回の `tick` として数える(`turns-mul`)。最後の変異が示すのは、証明の中の数え方が定理の式の乗算と結び付いていることだけである。
  - `Uar/Moves.antt` の証明が見つけるもの: terminate が世代を終了させずに再起動へ進む(`terminate-at`)。この変異は、証明がモデルの式をそのまま書いている箇所で拒否される。「再起動するワーカーは世代を持たない」の根拠が失われることを、拒否の理由として直接は示していない。
  - 補題が見つけるもの: キューに二重に入れる。

`Uar/Moves.antt` はモデルの変更を写して述べている。モデルだけを変異させると、その写しとの食い違いで `Uar/Moves.antt` が先に拒否され、その上の証明までは届かない。そこで、モデルと写しに同じ変異を入れられるよう、変異テストが複数のファイルを対象に取れるようにした。上の I-1、I-2、I-3、I-10、I-11、S-1、S-2、S-4、S-5、S-6、S-8、S-9、S-10 の変異のうち18個はこの形である。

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
| 12 | `tick` の中のアクター | `tick` が、その tick でのアクターの応答を引数に持つ。step の応答は、ctx 呼出しの列と結果である。呼出しの結果を見て次の呼出しを変える形にはしていない。遷移は決定的なので、ある状態から始まる tick でアクターが実際に行う呼出しの列は一つに決まり、その列を応答として与えれば同じ入力列になる。この対応は証明していない |
| 13 | ホスト向け出力 | `tick` の結果(Progress、Idle、Stopped)を `HostOut` に加えた。操作の結果は `answer`、操作の列の結果は `answers` |

## 3. まだ無いもの

- **証明。** BW-2 の下界(ちょうど j 個のときに j+1 回目より前には渡されないこと)。BW-3 の N は上界であり、これより小さい数では足りない例があることは示していない。不変条件(I-1〜I-12)と S-1〜S-11 はすべて済んだ。S-8 の「中断した試行は高々1回」は、回数を数える形では述べていない(§1.1)。
- **ツリーの整形式性の残り。** いまあるのは「どのワーカーも `workers` にちょうど1回現れる」と「祖先の列は、空であるか、親と親の祖先の列をつないだものである」の2つである。根が1つである、watches が自分自身を含まず重複しない、`cap ≥ 1`、`W ≥ 1` は、それを使う証明を書くときに `WellFormed` に加える。S-8 の証明は `W ≥ 1` を使わなかった。`Runtime::new` の検査(§2.2)に対応する。
- **整形式性の逆向き。** Invalid と答えられない入力列が、必ず操作の列の展開であること(§1.1)。

## 4. 決める必要があること

**数の表現。** いまは標準ライブラリの単項の自然数を使っている。計算でき、ネイティブコードに依存しない。一方、算術の自動証明(`omega`)は AnTT のネイティブな自然数にしか使えず、`nat` 拡張が要る。I-1、I-2、I-3、I-10、S-3、S-8 は順序と加減算の証明を含む。

項目8(Rattle の契約からモデルを参照する。設計書 §14.1)は合格した(`docs/phase0.md`)。そこで分かったのは、Rattle の契約が見る数は AnTT のネイティブな自然数であり、このモデルの単項の自然数とは別の型だということである。スパイクでは、数を扱うモデル関数に変換を挟み、変換を通した一致の補題を書いた。モデルをネイティブな自然数へ移すか、変換を挟み続けるかは、Kernel の操作をモデルの手続きに対して述べる証明を1つ書いて決めた。**モデルは単項の自然数のままにし、変換を挟む**(`docs/phase2.md` §1.1)。

Phase 1 の証明は、この選択を待たずに書いた。順序についての事実を少数の補題(`Uar/Cases.antt`)にまとめ、不変条件の証明はその補題だけを使う。表現を変えることになった場合に書き直すのは、その補題である。I-1、I-2、I-3、I-10、I-11、S-1〜S-11、BW-1、BW-2、BW-3 はこの進め方で書けた。補題は13個で、どれも数行の帰納法である。BW-3 は加算の交換と結合を標準ライブラリから使った。S-8 は減算の単調性の補題を4つ足した(`Uar/Window.antt` の `pred-le`、`sub-le`、`window-earlier`、`window-later`)。

## 5. 次の作業

設計書 §14.3 の Phase 1 の完了条件は「モデル上で P-01〜P-10、P-12、P-16 を証明。P-11 と P-17 に着手」である。Core Semantics §8.1 の対応表で、これらに対応する言明(I-1〜I-12、S-1〜S-11、BW-1〜BW-3)はすべて証明した。P-11 は上界として証明した。完了条件は満たしている。

1. Phase 2(Actor Kernel)に進む。最初に、Phase 0 が挙げた2点を片付ける。どちらも済んだ。`proofs/src/Lib.antt` の `mod Uar` は公開にした(ほかのライブラリから `uar.Uar.…` を参照できる)。数の表現は決めた(§4)。Phase 2 の記録は `docs/phase2.md` にある。
2. §3 の残り(BW-2 の下界、BW-3 の N が最小であること、`WellFormed` の残り、整形式性の逆向き)は、Phase 1 の完了条件には入っていない。Phase 2 で必要になったものから書く。
