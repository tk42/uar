# Phase 4 の進み具合

Phase 4 は統合の段階である(設計書 §14.3)。型付きファサード、ホストアダプタの基礎(駆動の周期、流入の制御、入力ログと再生)、サンプル2つ、実測、仮定の一覧を作る。本書は、何を決めたか、何を証明したか、何がまだかを記録する。

**状態(2027-01-01):** ホストアダプタを、`refine/` の Kernel の上の関数として書いた(`Adapter.antt`)。そして、設計書 §6.6 の規約のうち、入力ログと再生(T-22)、期限(T-20)、効果の結果(T-21)、流入の制御(T-23)について、それを満たすことを証明した(`Adapted.antt`)。同じ試験を具体的なラウンドの列でも計算した(`Adapting.antt`)。Rattle の側では、このアダプタのうち入出力をしない部分を、契約が `Adapter.antt` の関数に等しいと言う Rattle のコードとして書いた(`runtime/adapter`、§4)。入出力をする殻(main)は、まだ無い。

## 1. 決めたこと

### 1.1 アダプタを関数として書く

設計書 §6.6 は、アダプタを検証の対象の外に置く。コアの定理は、アダプタがどんな順でホスト操作を呼んでも成り立つからである。アダプタの誤りが壊しうるのは、外界との対応(入力の漏れ、効果の重複、遅れ)である。

それでも、アダプタのうち入出力をしない部分は決定的な計算である。期限の表、効果の結果の振り分け、流入の方針、入力ログがそれに当たる。そこで、これを `refine/` の Kernel(`c_perform`)の上の関数として書き、規約を定理として示すことにした。入出力(実時計を読む、外界から受け取る、外界へ出す)は、ラウンドへの入力(`Round`)と、外界へ渡す出力の列(`sent`)として外に出す。

Rattle の側の殻は、この関数を契約にして書く。そうすれば、殻のうち入出力をしない部分も、ビルドのたびに検査される。

### 1.2 現在の世代は Kernel の状態から読む

設計書 §6.6 では、アダプタは観測イベントから各ワーカーの現在世代を知る、としていた。ここでは、Kernel の状態から読む(`a_current`。ワーカーが生きていればその世代)。

観測イベントから作る表は、Kernel の状態と一致することを別に示す必要がある。状態を読めば、その必要が無い。読むだけなので、コアの不変条件には触れない。Rattle の側では、読み取りだけの問い合わせを Kernel に1つ足すことになる。

### 1.3 1つのラウンド

`a_round` は、次の順に行う。

1. 経過した論理時間だけ `advance` する。
2. 期限を調べる。期限を出した世代が生きていなければ、表から消す。生きていて、まだ期限でなければ残す。期限なら `inject` し、入らなければ次のラウンドのために残す。
3. 効果の結果を振り分ける。要求した世代が生きていなければ破棄し、記録する(`discarded`)。生きていれば `inject` し、入らなければ待たせる(`waiting`)。
4. 外界からの入力を、方針に従って受け取る。
   - 保持(`keep`):待ち行列に置く。待ち行列が満杯なら、数えて捨てる。
   - 置換(`latest`):同じキーで置換の方針の入力が待っていれば、それを取り除いてから置く。
   - 破棄(`drop`):すぐ `inject` し、入らなければ数えて捨てる。

   待ち行列は、置いた順に `inject` を試す。入らなかったものは待ち続ける。
5. `tick` を、Idle か Stopped が返るか、上限回数に達するまで行う。
6. `drain` で出力を取り出す。アプリケーションが与える関数 `read` が、出力が期限の要求か、外界へ渡すものかを決める。期限の要求は表に入れ、それ以外は `sent` に足す。

ホスト操作は、行うたびにログに足す(`a_op`)。

## 2. 証明したこと

    -- Adapted.antt。ラウンドの列の後、Kernel の状態は、ログを初期状態から再生したものに等しい
    replay : (c0 : CState Msg Out St Code) (rs : List (Round Msg))
        → (a_rounds cfg sh cp act read k hm rs (a_start c0)).acc
          ≡ c_play cfg sh cp (a_rounds cfg sh cp act read k hm rs (a_start c0)).log (record { st = c0; log = [] })

- **入力ログと再生(T-22)。** `replay` は、どんなラウンドの列の後でも、Kernel の状態と観測イベントの列が、ログを初期状態から再生したものに等しいことを言う。アダプタは、ログにあるホスト操作を、その順に行うこと以外に、Kernel に何もしていない。再生は同じ操作を行うので、同じ状態、答え、観測イベントを与える(T-11)。外界へ渡すのはアダプタだけなので、再生は外界に何も反映しない。
  - 証明は、ラウンドの部品のそれぞれが「状態はログの再生に等しい」を保つことを示し、それをつなぐ。`play-snoc`(列の最後に1つ足して再生すると、再生してからその操作を行ったものに等しい)が要になる。
- **期限(T-20)。**
  - `not-due`:世代が生きていて、まだ期限でない期限は、表に残り、何も `inject` されない。
  - `ended-forgotten`:世代が生きていない期限は、`inject` されずに消える。
- **効果の結果(T-21)。**
  - `reply-ended`:要求した世代が生きていない結果は、`inject` されず、破棄の記録に足される。
  - `reply-live`:要求した世代が生きている結果は、その世代が生きている状態で、そのワーカーに `inject` される。
- **流入の制御(T-23)。**
  - `hold-kept`:保持の方針の入力は、待ち行列に置かれるか、数えられる。失われない(待ち行列の長さと捨てた数の和が1つ増える)。
  - `others-none`:置換の方針の入力が来ると、同じキーで置換の方針の入力は、ほかに待っていない。`latest-takes` と合わせて、置換の方針では、キーごとに最新の1件だけが待つ。

**具体的な入力での試験。** `Adapting.antt` で、アクターを書き、ラウンドの列を初期状態から行って計算した。どれも `refl` で通る。期待する値は、設計書の記述から手で導いて書き、最初に書いた値で通った。

| 試験 | 定理 | 確かめたこと |
| --- | --- | --- |
| T-20 | `t20-early`、`t20-waits`、`t20-due` | 時刻 0 に時刻 5 の期限を出し、時刻を 2、2、1 と進める。時刻 4 までは何も届かず、期限は表に残る。時刻 5 で届き、ワーカーが応答を出す |
| T-20 | `t20-ended`、`t20-gone` | 期限の前に世代が失敗して再起動されると、期限は届かず、表から消える |
| T-21 | `t21-not-taken`、`t21-discarded` | 失敗して再起動された後に、前の世代への結果が来ると、新しい世代には届かず、破棄が記録される |
| T-21 | `t21-live` | 生きている世代への結果は届く |
| T-23 | `t23-keep-waits`、`t23-keep-counted` | 容量 1 の Mailbox に保持の方針で3件。待ち行列の上限は 2。1件が入り、1件が待ち、1件が数えられる |
| T-23 | `t23-latest` | 置換の方針で同じキーの3件。2件目が1件目を置き換えて入り、3件目は満杯の Mailbox の前で1件だけ待つ |
| T-23 | `t23-drop-counted`、`t23-drop-gone` | 破棄の方針で3件。1件が入り、2件が数えられ、何も待たない |

**否定的な確認。** アダプタを1か所ずつ誤らせた6通りを、すべて拒否した(`tests/negative/antt/refine.mutants`)。どれも名指しした証明の中で拒否された。

- 期限の前に `inject` する → `not-due`
- 終わった世代の期限も `inject` する → `ended-forgotten`
- 終わった世代への結果を `inject` する → `reply-ended`
- ホスト操作をログに書かない → `op-logged`
- 置換の方針で古い入力を残す → `keeps-none`
- 保持の方針で、待ち行列が満杯のとき数えずに捨てる → `hold-kept`

**遅いカーネルでの再検査。** `replay`、`t20-due`、`t21-discarded`、`t23-latest` を遅いカーネルで再検査した。4つとも通った。公理は使っていない。`replay` は 569 項目に依存し、そのうち 266 項目がネイティブコードの答えを使っている。

## 3. まだ確かめていないこと

- **Rattle の側の殻。** `a_round` を契約にした Rattle の関数と、Kernel の現在世代を読む問い合わせは書いた(§4)。その外側で入出力をする main は、まだ無い。
- **Kernel の型。** Rattle の Kernel は、メッセージ、出力、状態の型についてジェネリックにした(`docs/phase2.md` §2.7)。Rattle の側のアダプタも同じ型についてジェネリックである(§4)。
- **効果の識別子。** 設計書 §6.6 は、効果の識別子を Pid と世代の中の通し番号の組にする。ここでは、結果が宛先の世代(ワーカーと世代)を持つことだけを使っている。通し番号と、外界の側での冪等キーとしての使い方は、アプリケーションの出力の型に任せている。
- **期限の宛先。** 期限は、出力を読む関数 `read` が作る。出したワーカーと世代は、アクターが自分で出力に書く(init で受け取る世代を状態に持つ)。Kernel は出力を出したワーカーを記録しない。
- **時計と符号化。** 実時計と論理時刻の対応、ログのバイト列への符号化、ポート形態の枠は、まだ無い。
- **型付きファサード、サンプル、実測、仮定の一覧。** まだ無い。

## 4. Rattle の側のホストアダプタ

`runtime/adapter` に、新しいクレート `uar_adapter`(`#![total]`)を作った。§1.3 のラウンドのうち入出力をしない部分を Rattle のコードとして書き、どの手続きにも、refine/ の同じ名前の関数(`Adapter.antt`。名前の前に `a_` が付く)に等しいと言う契約を付けた。VM でビルドし、契約の証明まで通った。`refine/` と `proofs/` は変えていない。クレートは `uar_kernel` に依存し、Kernel はアダプタに依存しない。

### 4.1 決めたこと

**Kernel の問い合わせ。** §1.2 のとおり、アダプタは現在の世代を Kernel の状態から読む。Kernel に、読むだけの問い合わせを足した(`runtime/kernel/src/lib.rt` の末尾)。どれも `&self` を受け取り、状態を変えない。

    impl Config { pub fn rid(&self) -> u64  ensures { result ≡ self.now.rid } }
    impl<M: Drop, O: Drop, S: Drop> Kernel<M, O, S> {
        pub fn current_gen(&self, w: usize) -> Option<u64>
            ensures { result ≡ specs.a_current self.now w }
    }
    impl<M: Drop, O: Drop, S: Drop> Acc<M, O, S> {
        pub fn of(c: Kernel<M, O, S>) -> Acc<M, O, S>   ensures { result ≡ specs.c_fresh c }
        pub fn current_gen(&self, w: usize) -> Option<u64>   ensures { result ≡ specs.a_current self.now.st w }
        pub fn time(&self) -> u64   ensures { result ≡ self.now.st.now }
        pub fn between_steps(&self) -> bool   ensures { result ≡ specs.is_none self.now.st.running }
    }

`a_current` は refine/ の関数で、Kernel の仕様(`specs/Lib.antt`)が取り込む。`Config` と `Kernel` のフィールドは非公開なので、別のクレートから読むには、こうした関数が要る。`rid` は inject の宛先に、`time` は期限の比較に、`of` は最初の状態に使う。`between_steps` の理由は下の **受理されなかったメッセージ** に書く。Kernel の証明に足した補題は、`a_gen_of` の定義の式1つ(`gen_of-is`)である。

**別のクレートにした。** アダプタを Kernel のクレートの中のモジュールにせず、別のクレートにした。契約も、モデル(`impl Model`)も、別のクレートから問題なく使えた。別のクレートの、モデルと非公開のフィールドを持つ型(`Acc`、`Config`、`Shape`)が現れる再帰の大きさの定義(下の `-settled`)は、その型の読み方を引数に取る(`Acc-read-Hidden` など。上流の `compiler/proving/statements/README.md`「Hidden parts」)。別のクレートにしたことで、タクティクの規則もクレートごとに分かれた。アダプタの規則には、Kernel の操作(`c_operate`、`c_perform`)の定義の式を入れない。アダプタの証明は、Kernel の操作を、Kernel の契約が言う値のまま扱い、中を見ない。

**型。** refine/ の型に対応する型を書いた。契約からは、それぞれ refine/ の型に見える。

    pub enum Policy { Keep, Latest, Discard }                                   // specs.Policy
    pub struct Inbound<M> { pub policy: Policy, pub key: u64, pub worker: usize, pub msg: M }
    pub struct Deadline<M> { pub worker: usize, pub generation: u64, pub due: u64, pub msg: M }
    pub struct Reply<M> { pub worker: usize, pub generation: u64, pub msg: M }
    pub enum Ask<M, O> { At(Deadline<M>), Out(O) }                             // specs.Ask M O
    pub struct Round<M> { pub dt: u64, pub replies: Vec<Reply<M>>, pub inbound: Vec<Inbound<M>> }
    pub struct Adapter<M, O, S> { acc, log, deadlines, held, waiting, dropped, discarded, sent }

- refine/ の方針の `drop` は、Rust の `Drop` と紛れるので `Discard` にした。契約からは `drop` である。
- refine/ の世代のフィールド `gen` は、Rust の予約語なので Rattle のフィールドの名前にできない(「this keyword isn't supported yet」)。フィールドは `generation` で、モデルがそれを `gen` に写す。Kernel の `Worker` と同じである。
- `Ask` の期限の場合は `At` にした。型 `Deadline` と同じ名前の場合にすると、契約の中の名前が型と場合のどちらを指すかが分かれる(上流の同じ文書「A type and a variant with one name」)。

**ログ。** refine/ のアダプタは、行ったホスト操作をすべてログ(`AState.log`)に書き、再生の定理(`replay`)はこのログについて述べる。Rattle の側では、メッセージはコピーできないので、操作を行いながら同じ操作をログに取っておくことはできない。そこで、ログを上流の `std::cell::Seen` の列(`Vec<Seen<Op<M>>>`)にした。`Seen<T>` は大きさの無い写しで、`Seen::of(&x)` は、契約から見た値の2つ目が `x` の値であることを契約に持つ(上流の `docs/REFERENCE.md`「Empty slots and snapshots」。値は組で、1つ目は所有のモデルである)。操作を Kernel に渡す前に `Seen::of(&op)` を取り、ログの末尾に足す。

- 実行時には、ログは何も持たない。列は長さだけを数える(大きさの無い要素の `Vec`)。
- 契約から見たログは、行ったホスト操作(`specs.HostOp M`)の列である。`Adapter` のモデルは `specs.AView M O S ℕ` で、refine/ の `AState` と同じフィールドを持ち、ログだけが `HostOp` の列である(`seen_ops` が `Seen` の列から見た値を取り出す)。tick の操作はアクターを持たないので、アクターを渡して refine/ の状態にする関数 `specs.a_full` を書いた(ログの各操作に `c_op_of` を当てる。Kernel の `with_actors` と同じ)。
- 契約は、`a_full` を通して、ログも含めて refine/ の状態に等しいと言う。したがって refine/ の `Logged` と `replay` は、そのまま Rattle のアダプタについての主張になる。ログをバイト列に書くことは、ここではしない(Phase 5a)。

別の案として、ログを契約から外し、ほかのフィールドだけを refine/ と等しいと言うこともできた。それでは再生の定理が Rattle の側に届かない。`Seen` で、ログを持たずに契約に残せた。

**アプリケーションの `read`。** 出力を期限の要求と外界へ渡すものに分ける関数は、trait `Reads<M, O>` の実装である。`Actors` と同じ形で、ghost のメンバー `reads` が refine/ の `read` を与え、メソッド `read` は、それと等しい答えを返すことを契約に持つ。

    pub trait Reads<M, O> {
        ghost reads: { Self → O → specs.Ask M O };
        fn read(&self, o: O) -> Ask<M, O>
            ensures { result ≡ reads self.now o };
    }

アダプタの手続きは `A: Actors<M, O, S>` と `R: Reads<M, O>` についてジェネリックである。1つの型が両方を実装してよい(例の `Clock`)。

**受理されなかったメッセージ。** refine/ のアダプタは、inject が受理されなかった期限、効果の結果、待っている入力を、そのまま表や待ち行列に戻す。Rattle の側では、メッセージは inject に動かしたので、手元に無い。受理しなかった送信は、答え(`SendResult`)にメッセージを入れて返すので、そこから取り出して戻す。そのために、次の2つが要った。

- 答えが返したメッセージが、渡したメッセージであること。refine/ の `c_deliver` の場合分けで示した(`proofs/Equations.antt` の `carries-*`、`inject-taken`、`inject-back`)。
- ステップの途中(実行中のワーカーがある)では、Kernel の inject は Invalid と答え、メッセージを返さない。そこでアダプタは、`between_steps` で先に調べ、ステップの途中なら Kernel を呼ばずに、同じ操作をログに書き、メッセージを手元に残す。refine/ では、この inject は状態を変えず、観測イベントも無い(`inject-idle`、`taken-idle`)。ホスト操作の間は、実際にはステップの途中にならない。その性質は Rattle の側の契約に無いので、この場合を書いた。

これを1つの手続き `offer` にまとめた。契約は、状態が refine/ の `a_inject` に等しいこと、返すメッセージが有るのは `a_took` が偽のときだけであること、返したメッセージは渡したものであることである。

**捨てた入力の数。** refine/ の `dropped` は自然数で、上限が無い。Rattle の側は `u64` である。ラウンドは、外からの入力の数より多くはそれを増やさない。そこで、ラウンドを行う手続きは、その和が `u64` に収まることを呼ぶ側に求める(`requires room`)。ラウンドの列では、列の入力の数の和(`specs.inbound_total`)で述べる。手続きはどれも、`dropped` がどれだけ増えうるかを `ensures room` に書く。入出力をする殻は、`dropped()` を読んで、この条件を実行時に確かめられる。

### 4.2 契約

どの手続きも、refine/ のアダプタの引数(`cfg`、`sh`、アクター、`read`、tick の上限 `k`、待ち行列の上限 `hold_max`)を受け取る。契約が refine/ の関数を名指すためである。Kernel の操作は、候補のワーカーを選ぶ関数に `c_first` を使うので、refine/ の `cp` はそれである。Kernel の操作の `requires`(通し番号と世代の上限)を呼ぶ側が示し、どの手続きもそれを保つ(`ensures seq`、`ensures bounded`。Kernel と同じ)。

    impl<M: Drop, O: Drop, S: Drop> Adapter<M, O, S> {
        pub fn start(c: Kernel<M, O, S>) -> Adapter<M, O, S>
            ensures { result ≡ specs.a_begin c }
        pub fn round<A: Actors<M, O, S>, R: Reads<M, O>>(
            self, cfg: &Config, sh: &Shape, act: &A, rd: &R, k: u64, hold_max: usize, r: Round<M>,
        ) -> Adapter<M, O, S>
            requires seq { … }  requires bounded { … }
            requires room { self.dropped + length r.inbound ≤ 18446744073709551615 }
            ensures {
                specs.a_full (A-Actors.actors act.now) result
                ≡ specs.a_round cfg.now sh.now specs.c_first (A-Actors.actors act.now) (R-Reads.reads rd.now) k hold_max
                    r (specs.a_full (A-Actors.actors act.now) self)
            }
            ensures room { result.dropped ≤ self.dropped + length r.inbound }
        pub fn rounds<A, R>(self, …, rs: Vec<Round<M>>) -> Adapter<M, O, S>
            requires room { self.dropped + specs.inbound_total rs ≤ 18446744073709551615 }
            ensures { specs.a_full (…) result ≡ specs.a_rounds … rs (specs.a_full (…) self) }
        pub fn dropped(&self) -> u64
    }

`a_begin c` をアクターを渡して見たもの(`a_full act (a_begin c)`)は、どのアクターについても refine/ の `a_start c` である(ログが空だから)。ラウンドの部品も同じ形の契約を持つ(非公開)。`run`(`a_op`)、`offer`(`a_inject`)、`fire_due`、`fire_one`、`fire_each`、`fire`、`reply_one`、`reply_each`、`replies`、`hold`、`take_by`、`take_each`、`flush_one`、`flush_each`、`flush`、`ticks`、`read_one`、`read_each`、`drain` で、それぞれ refine/ の同じ名前の関数に等しい。たとえば期限を1つ調べる手続きは次のとおりである。

    fn fire_one<A, R>(self, cfg, sh, act, rd, k, hold_max, d: Deadline<M>) -> Adapter<M, O, S>
        ensures {
            specs.a_full (A-Actors.actors act.now) result
            ≡ specs.a_fire_one cfg.now sh.now specs.c_first (A-Actors.actors act.now) (R-Reads.reads rd.now) k hold_max
                d (specs.a_full (A-Actors.actors act.now) self)
        }
    {
        if !self.live(d.worker, d.generation) { return self; }
        if self.acc.time() < d.due { let mut s = self; s.deadlines.push(d); return s; }
        self.fire_due(cfg, sh, act, rd, k, hold_max, d)
    }

列を読む手続き(`fire_each` など)は、Kernel の `play_from` と同じく、`get(0)` で空かを見てから `remove(0)` で先頭を取り出して動かし、残りで自分を呼ぶ。置換の方針で同じキーの入力を除く `others`(refine/ の `a_others`)は、先頭を取り出し、残りに自分を呼んでから、残すなら `insert(0, …)` で先頭に戻す。

**例。** 具体的なアクターと `read` を渡す total な関数を書いた(`rounds_clock`)。アクターは `Adapting.antt` の `clock` で、型 `Clock` が `Actors<u64, u64, u64>` と `Reads<u64, u64>` の両方を実装する。メンバーは refine/ の `clock` と `read` そのものである。`rounds_clock` は、最初の状態(`Kernel::start`)から `Adapter::start` を作り、ラウンドの列を行う。契約は次のとおりである。

    pub fn rounds_clock(cfg: &Config, sh: &Shape, n: usize, m: usize, k: u64, hold_max: usize, rs: Vec<Round<u64>>)
        -> Adapter<u64, u64, u64>
        requires room { specs.inbound_total rs ≤ 18446744073709551615 }
        ensures {
            specs.a_full specs.clock result
            ≡ specs.a_rounds cfg.now sh.now specs.c_first specs.clock specs.clock_read k hold_max rs
                (specs.a_start (specs.c_start n m))
        }

これで、`Adapting.antt` の試験(T-20、T-21、T-23)は、この Rattle の関数の結果についての主張になる。アダプタのジェネリックな手続きは「アクターと `read` のメソッドが終わるなら、終わる」として証明される。`rounds_clock` が、具体的なアクターと `read` についてそれを検査する(`docs/phase2.md` §2.6 の T-12 と同じ)。

### 4.3 証明

手で答えた契約のゴールは無い。公理も使っていない。補題は `runtime/adapter/proofs/Equations.antt`(101個、約700行)に書き、タクティクの規則に加えた。

- refine/ のアダプタの関数の定義の式。`a_op`、`a_fire_due`、`a_fire_one`、`a_reply_one`、`a_hold`、`a_take_by`(方針ごとに3つ)、`a_flush_one`、`a_read_one`(2つ)の式と、列を読む関数(`a_fire_each`、`a_reply_each`、`a_take_each`、`a_flush_each`、`a_read_each`、`a_rounds`、`a_others`、`inbound_total`)の `get(0)` の形の式(`-empty`、`-head`)。`a_ticks` は `0 < n` のとき `n - 1` で述べる(Kernel の `end_down-pred` と同じ)。`a_hold` と `a_take_by` の `suc s.dropped` は、Rattle の側の `s.dropped + 1` の形にした。
- 答えを読む関数(`a_sent_ok`、`a_taken`、`a_busy`、`a_outs`、`a_is`、`a_keeps`)と、このクレートの仕様の関数(`seen_ops`、`sent_back`、`out_back`、`or_else`)の式。`with_actors` を末尾に1つ足した形にする式(`with_actors-snoc`)と、`seen_ops` の同じ形の式。`c_op_of`、`is_none`、`c_fresh` の式。
- **inject が受理しなかったメッセージ(4つ)。** `inject-taken` と `inject-back` は、ステップの間の inject について、答えがメッセージを返すのは受理されなかったときだけで、返したメッセージは渡したものであることを言う。証明は、`c_deliver` の各段(`c_deliver_live`、`c_deliver_life`、`c_deliver_phase`)について `cond_holds` で場合を分ける(`carries-*`)。`inject-idle` と `taken-idle` は、ステップの途中の inject が状態を変えず、受理されないことを言う。
- **`proofs/Invariants.antt`。** 再帰の大きさは、列の長さ(`others` と、列を読む6つ)と、tick の残りの回数(`ticks`)である。列の要素は型 `M` か `O` を含むので、大きさがその最後の値によらないこと(`-settled`)を、Kernel と同じく `map-length` で示した。
- それより前のビルドは、名前の誤り(上の `gen`、方針の `drop` と `native.List` の `drop` の重なり)、`-settled` の読み方の引数、補題の中で使う定義の `unfolding` で止まった。証明まで進んだ最初のビルドで残ったゴールは、`start`(`c_fresh` の式が無かった)と、`offer` とそれを使う4つの手続き(`is_none` の式が無かった)だけだった。その2つの式を足すと、すべて通った。

### 4.4 否定的な確認

`runtime/negative/mutants.sh` に26通りを足した。足したものと、既存の2通り(`deliver-ignores-runtime`、`first-seq-one`)を実行し、すべて拒否された(`refused 28, accepted 0`。28通りで8分19秒。その後で1通りを直し、それも拒否された)。どれも、誤らせた手続きか、それを呼ぶ手続きのゴールで拒否された。

- **refine/ のアダプタのミュータントと同じ誤り(6通り)。** 期限の前に inject する(`adapter-deadline-early` → `fire_one`)、終わった世代の期限も inject する(`adapter-deadline-of-ended-fires` → `fire_one`)、終わった世代への結果を inject する(`adapter-reply-to-new-generation` → `reply_one`)、ホスト操作をログに書かない(`adapter-operation-not-logged` → `run`)、置換の方針で古い入力を残す(`adapter-latest-keeps-old` → `others`)、保持の方針で待ち行列が満杯のとき数えずに捨てる(`adapter-hold-loses-input` → `hold`)。
- **メッセージを動かすことに特有のもの(5通り)。** ステップの途中の inject をログに書かない(`adapter-idle-not-logged` → `offer`)、ステップの途中でも Kernel を呼ぶ(`adapter-idle-calls-kernel` → `offer` の `taken` と `back`。メッセージが失われる)、受理されなかった期限、効果の結果、待っている入力を戻さない(`adapter-deadline-lost` → `fire_due`、`adapter-reply-lost` → `reply_one`、`adapter-flush-loses-input` → `flush_one`)。
- **順序と回数(4通り)。** 新しい効果の結果を待っていたものより先に振り分ける(`adapter-replies-new-first` → `replies`)、Idle の後も tick を続ける(`adapter-ticks-past-idle` → `ticks`)、tick の前に drain する(`adapter-drains-before-ticks` → `round`)、外界へ渡す出力を逆の順にする(`adapter-sent-reversed` → `read_one`)。
- **モデル、上限、規則(4通り)。** `Discard` を契約から `keep` に見せる(`adapter-model-discard-is-keep` → `take_by`)、ログを契約から空に見せる(`adapter-model-log-forgets` → `run`)、`hold` の `requires room` を外す(`adapter-hold-no-room` → `hold` の `overflow_add-dropped`)、`inject-back` を規則から外す(`adapter-rules-without-inject-back` → `offer` の `back`)。
- **例のアクターと `read`(5通り)。** `Clock` の失敗の理由を変える(`adapter-clock-fail-code` → `on_step` の実装が refine/ の `clock` に一致しない)、期限を1つ遅くする(`adapter-read-due-late` → `read` の実装が refine/ の `read` に一致しない)、`read` に終わらないループを入れる(`adapter-read-loops` → `read` の本体の `loop-o-*`)、`read` に `#[partial]` を付ける(`adapter-read-partial` → `rounds_clock` の `rounds-ends`、`rounds-allowed`)、`on_step` に `#[partial]` を付けて終わらないループを入れる(`adapter-clock-partial-loops` → 同じく `rounds_clock`)。最後の2つは T-12 で、停止しない `read` やアクターは、それを渡す total な関数で拒否される(`docs/phase2.md` §2.6)。
- **Kernel の問い合わせ(2通り)。** 生存していない世代も現在の世代と答える(`query-gen-of-ended` → `current_gen`)、`between_steps` を逆に答える(`query-between-inverted` → `between_steps`)。
- 最初の実行では、期限を1つ早くするミュータント(`due: o - 101`)が、契約のゴールのほかに、引き算があふれるゴールでも拒否された。誤りの理由を1つにするため、1つ遅くする形(`due: o - 99`)に直し、それだけを実行し直して、`read` の契約のゴールだけで拒否されることを確かめた。

全体では167通りになった。167通りすべての実行はしていない。

### 4.5 ビルドの時間

2 vCPU の VM で測った。`refine/` は変えていないので、論理は作り直していない。

| ビルド | 時間 |
| --- | --- |
| Kernel(問い合わせを足した後) | 97.9 秒(§2.7 のジェネリックな Kernel は 58.5 秒) |
| アダプタのクレート(Kernel はキャッシュから) | 10〜16 秒。最初に通ったビルドは 12.1 秒 |
| ミュータント 28通り(足した26通りと既存の2通り。Kernel の4通りは1通り約2分) | 8分19秒 |

GitHub Actions のワークフロー `rattle` は、2つのクレートをビルドするようにした(`.github/workflows/rattle.yml`)。

### 4.6 まだのこと

- **入出力をする殻。** 実時計を読んで `Round` の `dt` を作り、外界から受け取ったものを `Round` に入れ、`sent` を外界へ渡す main は、まだ無い。`sent` は refine/ と同じく増え続ける。外界へ渡した分を取り除く操作は、refine/ にも無い。殻を書くときに、その操作と、それが再生の定理に触れないことを決める。
- **ログの符号化。** ログは契約の上にしか無い(実行時には長さだけ)。再生のためにバイト列に書くには、`Op<M>` を操作の前に符号化する必要がある(メッセージの型に符号化を求める)。Phase 5a で扱う。
- **ステップの途中の inject。** ホスト操作の間は、実際にはステップの途中にならない(refine/ の `reached-bounds` が示す落ち着き)。Rattle の側の契約はこれを言わないので、アダプタはその場合も書いた。Kernel の操作の契約にこの性質を足せば、`between_steps` と `offer` の片方の分岐は要らなくなる。
- **`dropped` の上限。** 呼ぶ側が `requires room` を示す。殻は `dropped()` を読んで確かめる。
