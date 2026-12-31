# Phase 0 の結果

設計書 §14.1 の合否表の結果を、確認できた順に記録する。期限は3週間を上限の目安とする(開始: 2026-12-31)。

## 合否表

| # | 確認すること | 結果 | 根拠 |
| --- | --- | --- | --- |
| 1 | AnTT をビルドでき、小さな証明を検査できる | **合格** | 下記「項目1」 |
| 2 | Rattle をビルドでき、上流サンプルが検証を通る | **合格** | 下記「項目2」 |
| 3 | 有界 FIFO の関数的な契約を証明できる | **合格** | 下記「項目3」 |
| 4 | `&mut Ctx` 越しに Kernel の構造体不変条件を保てる | **合格** | 下記「項目4」 |
| 5 | 幽霊型引数付きの `Addr<M>` と注入 trait が書ける | **合格** | 下記「項目5」 |
| 6 | checked カウンタのオーバーフロー義務を解消できる | **合格** | 下記「項目6」 |
| 7 | AnTT 単体で、遷移関数、不変条件1つ、有界待ちを証明できる | **合格** | 下記「項目7」 |
| 8 | Rattle の契約から AnTT のモデル関数を参照できる | **合格** | 下記「項目8」 |
| 9 | AnTT のモデルを具体的な入力で評価できる | **合格** | 下記「項目9」 |

## 項目1: AnTT のビルドと証明検査

**結果: 合格**(2026-12-31)

GitHub Actions のワークフロー `antt` で確認した。

| 実行 | 内容 | 結果 |
| --- | --- | --- |
| [52861897757](https://github.com/tk42/uar/actions/runs/52861897757) | キャッシュなし。AnTT をソースからビルドして検査 | 成功。ビルド 12分51秒、ジョブ全体 13分13秒 |
| [52863973468](https://github.com/tk42/uar/actions/runs/52863973468) | ビルド済みバイナリをキャッシュから復元して検査 | 成功。ジョブ全体 23秒 |

確認できたこと。

- **ビルド。** 上流のコミット `3237c14` の `antt/` を、`cargo build --release -p antt -p antt-core` でビルドできた。標準ランナー(4 vCPU、15.3 GiB)に収まった。
- **検査。** `proofs/src/Smoke.antt` の2宣言が受理された(`2 declaration(s) admitted, 0 rejected, 0 with holes`)。検査時間は 0.29 秒。
- **遅いカーネルでの再検査。** `antt-core --show uar.Smoke.smoke` が `passed` を返した。公理なし、ネイティブコードに依存した項目は 0。
- **偽の命題の拒否。** `tests/negative/antt/src/Reject.antt`(`double 21 ≡ 43`)は、終了コード 1 と `TypeMismatch` で拒否された。成功が空虚でないことの確認である。

2回目の実行で記録された環境。

| 項目 | 値 |
| --- | --- |
| ランナーイメージ | `ubuntu24 20261129.29.1` |
| カーネル | `7.0.0-1018-aws` |
| CPU | Intel Xeon 6975P-C、論理 CPU 4 |
| AVX2 | あり |
| メモリ | 15.3 GiB |
| Rust ツールチェーン | `nightly-2026-08-15` |

カーネルは 7.0 で、Rattle の実行ファイル定理が仮定する 6.18 ではない。AnTT 単体の証明検査には影響しないとみなす(`docs/assumptions.md`)。

分かったこと。

- プロジェクトは `antt-project.json` と `src/Lib.antt`(`mod` 行で全モジュールを列挙)で構成する。標準ライブラリは manifest の `mounts` で上流の `antt/lib` を指す。
- 定義は既定で不透明で、計算による証明には `unfolding` が要る。
- 完全修飾名は `ライブラリ名.モジュール名.定義名`(例: `uar.Smoke.smoke`)。
- 終了コードは、0 が受理、1 が拒否、2 が呼び出しの誤り、3 が判定不能。

## 項目2: Rattle のビルドと上流サンプルの検証

**結果: 合格**(2026-12-31)

Google Cloud の VM `rattle-build` で、上流のコミット `3237c1496bb7566637d2bacf51c67d8c984d4e56` をビルドした。手順は `infra/gcp/rattle-vm-startup.sh` にある。VM の環境は `docs/assumptions.md` に記録した。

- **コンパイラのブートストラップ。** `rattle/bootstrap.sh` が Stage 0 から Stage 5 まで進み、正常に終了した。所要時間は 4時間8分(12 vCPU、48 GiB)。上流の目安(12コア、32 GiB で4〜6時間)の範囲である。
- **上流サンプル。** `echo hello | bazel run //tests/programs/cat` が成功し、`hello` を出力した。Bazel は59個のアクションを実行し、所要時間は6分19秒だった。アクションには `//library/core:core`、`//library/os:os`、`//library/std:std` の契約と定理の検査と、`//tests/programs/cat:cat` の判定の検査が含まれる。
- **全体。** 起動スクリプトの開始から終了まで 15,355 秒(4時間16分)。ディスクの使用量は 58 GB のうち 22 GB。

各段階の開始時刻(UTC)は次のとおり。

| 段階 | 開始 |
| --- | --- |
| Stage 0 | 00:24:46 |
| Stage 1 | 00:42:03 |
| Stage 2 | 03:02:44 |
| Stage 3 | 04:11:39 |
| Stage 5 | 04:30:40 |
| サンプルのビルド | 04:32:56 |
| 終了 | 04:39 ごろ |

Stage 4 の開始時刻は読み取っていない。時間の大半は Stage 1(2時間20分)と Stage 2(1時間9分)である。

確認していない点が2つある。

- ブートストラップのログには、コンパイルされなかった関数や、呼出しのまま残った関数についての注記が出ていた。上流の未完成の部分とみて合否には数えていないが、内容は調べていない。項目3以降で Rattle のコードを書くときに、同じ注記が自分のコードに出るかを見る。
- VM のカーネルは 7.0 系で、Rattle の実行ファイル定理が仮定する Linux 6.18 と一致しない(`docs/assumptions.md`)。ここで確かめたのは、ビルドと検査が通り、サンプルが動くことである。

ビルドの後、VM のマシンタイプを `e2-standard-2` に下げて停止した。ビルドの成果物はディスクに残っている。

## 項目3〜6、8 に共通の手順

5項目とも、小さな Rattle のクレートを書き、VM `rattle-build` で証明つきでビルドして確かめた(2026-12-31)。

- **コード。** `spike/rattle/` にある。項目ごとに1クレートで、`src/` がコードと契約、`specs/` が契約から参照する AnTT の定義、`proofs/` が AnTT の証明である。合わせて約690行。
- **環境。** 上流のコミットは項目2 と同じ `3237c1496bb7566637d2bacf51c67d8c984d4e56`。マシンタイプは `e2-standard-2`(2 vCPU、8 GiB)のままで足りた。カーネルは `7.0.0-1022-gcp`。
- **ビルド。** `spike/rattle/vm.sh sync` でクレートを VM の上流ワークスペースの `uar/` へ写し、上流の Bazel ワークスペースの一部としてビルドする。上流の規則では、ビルドは証明の検査を含み、証明が1つでも通らなければ失敗する。

      $ spike/rattle/vm.sh build //uar/counter:uar_counter //uar/fifo:uar_fifo \
            //uar/kernel:uar_kernel //uar/borrowed:uar_borrowed //uar/addr:uar_addr \
            //uar/model:uar_model //uar/demo:uar_demo
      INFO: Analyzed 7 targets (5 packages loaded, 27 targets configured).
      INFO: Build completed successfully, 12 total actions

  クレート1つのビルドは、契約、定理、型付けの検査を含めて10秒から1分だった。例外は項目8 の最初のビルドで、28分25秒かかった(下記)。
- **否定的な確認。** `spike/rattle/negative/mutants.sh` は、クレートを1か所だけ誤った内容に書き換えた写しを31通り作り、それぞれをビルドする。31通りすべてが拒否された(`refused 31, accepted 0`、所要4分19秒)。項目ごとの内訳は各節に書く。これは、証明がコードと契約の該当箇所に実際に依存していることの確認である。
- **実行。** 項目4 の Kernel を実行ファイルにした `//uar/demo:uar_demo` は、`main` の契約 `result ≡ 2` のとおり、終了コード 2 で終わった。
- **項目2 で残した点。** ブートストラップのログにあった「コンパイルされなかった関数」などの注記は、自分のクレートのビルドの出力には出なかった。

手で証明を書いたのは、項目5 の不変条件1つ(約30行)と法則2つ(どちらも `refl`)、項目8 のモデル関数との一致(約25行)だけである。ほかのゴールは、`proofs/Lib.antt` の1行で指定する既定のタクティク(`auto`)がすべて解いた。

    pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic

## 項目3: 不変条件付きの有界 FIFO

**結果: 合格**(2026-12-31)

`spike/rattle/fifo` で確認した。

```rattle
pub struct Fifo<T> {
    items: VecDeque<T>,
    cap: usize,
    ghost bounded: { length items ≤ cap },
}

pub fn push(&mut self, value: T) -> Result<(), T>
    ensures { (result, self.new) ≡ specs.push self.old value }

pub fn pop(&mut self) -> Option<T>
    ensures { (result, self.new) ≡ specs.pop self.old }
```

- **不変条件。** ghost フィールド `bounded` が、要素数が容量以下であることを述べる。値を作るときと、フィールドを書き換えた後に、ゴール `invariant_of-self` になる。
- **関数的な契約。** 契約から見た `Fifo<T>` の値は、古い順の要素の列と容量の組(`List T × ℕ`)である。`push` と `pop` の契約は、`specs/Lib.antt` に書いたモデル関数との等式で述べた。モデルの `push` は、満杯なら列を変えずに `Err value` を返す。モデルの `pop` は、列の先頭を返す。
- **証明。** 手で書いた証明はない。既定のタクティクがすべてのゴールを解いた。型引数 `T` についてジェネリックなままで通った。
- **否定的な確認。** 6通りを拒否した。満杯でも入れる(`invariant_of-self` と `returns` が残る)、契約を外して満杯でも入れる(`invariant_of-self` だけが残る)、先頭に入れる、最新を取り出す、モデルで満杯時に `Ok` を返す、`is_full` の判定を誤る。

限界が1つある。要素の格納は標準ライブラリの `VecDeque` に任せている。`VecDeque` 自身の契約(`push_back` は `self.new ≡ self.old ++ [ value ]`、`pop_front` は先頭と残り)は上流が証明済みで、ここで足したのは容量の不変条件とモデル関数との対応である。リングバッファを自分で書く場合の証明の量は測っていない。上流の例(`tests/programs/by_hand/slots`)では、固定長の配列に載せたスタックに約90行の手書きの証明が付いている。`VecDeque` はヒープを使うので、確保に失敗すると abort する。これは設計書 §8 が認めている範囲である。

## 項目4: `&mut Ctx` 越しの Kernel の不変条件

**結果: 合格**(2026-12-31)。縮退1 は不要である。

`spike/rattle/kernel` で確認した。変形を `spike/rattle/borrowed` に、実行ファイルを `spike/rattle/demo` に置いた。

```rattle
pub trait Actor {
    ghost next: { Self → ℕ → List ℕ × ℕ → Self × (List ℕ × ℕ) };

    fn step(&mut self, event: u64, ctx: &mut Ctx)
        ensures kept { ctx.new.1 ≡ ctx.old.1 }
        ensures model { (self.new, ctx.new) ≡ next self.old event ctx.old };
}

pub struct Kernel<A> {
    actor: A,
    ctx: Ctx,
    cap: usize,
    ghost agrees: { ctx.1 ≡ cap },
}

impl<A: Actor> Kernel<A> {
    pub fn run(&mut self, event: u64)
        ensures { (self.new.actor, self.new.ctx) ≡ A-Actor.next self.old.actor event self.old.ctx }
    {
        self.actor.step(event, &mut self.ctx);
    }
}
```

- **ジェネリックな呼び出し。** `Kernel<A>` は任意の `A: Actor` について一度だけ検査される。`run` は `&mut self.ctx` を渡して `A` の step を呼ぶ。`Ctx::send` は Outbox(項目3 の `Fifo`)にその場で入れ、満杯ならメッセージを返す。
- **不変条件。** `agrees` は、step に貸した `ctx` と、貸していない `cap` にまたがる。呼び出しの後にゴール `invariant_of-self` が出て、既定のタクティクが trait の契約 `kept` から解いた。`room`(`self.cap - self.ctx.len()`)の引き算があふれないことは、この不変条件から出る。
- **停止性。** クレート全体を `#![total]` にした。ジェネリックな `run` は「`A` のメソッドが止まるなら止まる」と述べられる。具体的なアクター `Echo` で Kernel を動かす `drive` は `#[total]` として通り、契約 `result ≡ 2` も通った。
- **モデル関数との対応。** trait の ghost メンバー `next` は、impl ごとのモデル上の step である。`run` の契約はそれを引き継ぐので、`drive` の結果を計算で決められた。
- **実行。** `bazel run //uar/demo:uar_demo` の終了コードは 2 だった。
- **否定的な確認。** 10通りを拒否した。trait から `kept` を外す(`run` の `invariant_of-self` が残る)、step に終わらないループを入れる(ループの不変条件と測度を求められる)、step を `#[partial]` にする(`drive` に `run-ends` などが残る)、step が `ctx` を別の容量のものに差し替える(`Echo` の `returns` が残る)、不変条件を弱める(`overflow_sub-result` が残る)、モデル関数を誤る、`drive` の結果を誤る、実行ファイルの終了コードを誤る、変形で枠の条件を1つずつ外す(2通り)。

分かったこと。設計に関わる。

- **呼び出しの後で Kernel が知っているのは、trait の契約が述べたことだけである。** 貸した部分と貸していない部分にまたがる不変条件を保つには、trait の契約に「step が変えないもの」を書く。この条件は impl ごとのゴールになる。`Echo` では既定のタクティクが `Ctx::send` の契約から解いた。貸した型の内側で閉じた不変条件(`Fifo` の `bounded`)には、何も書かなくてよい。
- **`#[total]` は trait の宣言には書いていない。** 停止性は、`#[total]` な関数がジェネリックな Kernel を具体的なアクターで使う箇所で要求される。止まらない step を持つアクターは、その箇所で拒否される。上流の文書(`compiler/proving/statements/README.md`)によると、trait のメソッドに `spec` を書けば、すべての impl に停止を課せる。これは試していない。
- **`Ctx` の形は2通りとも通った。** `kernel/` では、アクターが触れる部分を Kernel が所有する構造体 `Ctx` にまとめて貸す。`borrowed/` では、設計書 §8 の書き方に近づけて、step のたびに `Ctx<'a> { outbox: &'a mut Fifo<u64>, me: u32 }` を作る。後者では、契約から `&mut` のフィールドが組 `{ old, new }` として見える。trait の契約には、容量を変えないこと(`kept`)に加えて、`ctx` が指す先を差し替えないこと(`same`)が要る。
- **型は、`Drop` を付けない限り線形である。** `#[derive(Drop)]` を付けないと、値をスコープの終わりで捨てられない。`Fifo`、`Ctx`、`Kernel` に付けた。

確かめていないこと。アクターの表(複数のワーカー)を持つ Kernel、step の結果(`Step<State>`)による分岐、init、Drop に課す停止性は扱っていない。

## 項目5: 幽霊型引数付きの `Addr<M>` と注入 trait

**結果: 合格**(2026-12-31)

`spike/rattle/addr` で確認した。

```rattle
pub trait Message {
    const CHILD: u32;
    ghost into: { Self → types.Wire };
    ghost accepted: { (m : Self) → specs.accepts CHILD (into m) ≡ true };

    fn inject(self) -> Wire
        ensures { result ≡ into self };
}

#[derive_where(Drop)]
#[keyed_by(Message)]
pub struct Addr<M: Message> {
    child: u32,
    of: PhantomData<M>,
    ghost typed: { child ≡ M-Message.CHILD },
}

pub fn send_raw(&mut self, child: u32, wire: Wire) -> Result<(), (u32, Wire)>
    requires { specs.accepts child wire ≡ true }

pub fn send<M: Message>(&mut self, to: &Addr<M>, message: M) -> Result<(), M>
```

- **幽霊型引数。** `core::marker::PhantomData` がある。`Addr<M>` の `M` は値には現れない。
- **注入 trait。** `Message` は、`Wire`(Kernel の単一メッセージ型)への注入 `inject`、そのモデル関数 `into`、宛先の子 `CHILD`、法則 `accepted` を持つ。trait の定数と、法則を表す ghost メンバーが使えた。法則の証明は impl ごとに `proofs/Impls.antt` に書く。ここではどちらも `refl` である。
- **型付きの送信。** 型なしの `send_raw` は「宛先の子がこのメッセージを受け付ける」を事前条件に持つ(P-04 の段階2 の形)。型付きの `send` は事前条件を持たない。`send` の中で `send_raw` を呼ぶときのゴール `send_raw-requires` は、既定のタクティクが `Addr<M>` の不変条件 `typed` と法則 `accepted` から解いた(段階3 の形)。`accepts` は恒真ではない。
- **満杯のとき。** `send` は、満杯ならメッセージを元の型 `M` のまま返す(`Result<(), M>`)。先に `is_full` を確かめ、`send_raw` の `Err` の腕は `unreachable!()` にした。そこに到達しないことはゴールになり、既定のタクティクが解いた。
- **I-4。** `Router` に不変条件 `fits`(列のどのメッセージも宛先の子が受け付ける)を付けた。`send_raw` がこれを保つことは手で証明した(`proofs/Lib.antt`、補題3つ、約30行)。`send_raw` の事前条件を外すと、この証明は通らない。
- **否定的な確認。** 8通りを拒否した。impl が子の番号を取り違える(法則が `false ≡ true` になる)、`Addr` を別の番号で作る(`invariant_of-result` が残る)、`Addr` の不変条件を外す(`send_raw-requires` が残る)、`send_raw` で別の子へ送る、`Addr<Hello>` へ `Tick` を送る(型エラー `expected Hello, found Tick`)、満杯の判定を逆にする(`unreachable!` に到達し得る)、満杯で `Ok` を返すと述べる、`send_raw` の事前条件を外す。

分かったこと。

- **不変条件が境界の trait のメンバーを引くには、型に `#[keyed_by(...)]` が要る。** `Addr<M>` の不変条件は `M-Message.CHILD` を引くので、`#[keyed_by(Message)]` を付けた。
- **この形では、メッセージ型が宛先の子を決める。** `CHILD` は `M` の定数なので、同じ型のメッセージを受け付ける子が複数ある構成は表せない。設計書 §8 のとおり監視ツリーの宣言からアドレスを作るなら、子ごとの宣言を表す型を引数に取る形(`Addr<C>` と関連型 `C::Message`)になる。関連型は上流の文書と例にあるが、この形は試していない。

確かめていないこと。`Pid<M>`、`Wire` から `M` への射影(step の側)、子ごとの宣言を表す型。

## 項目6: checked カウンタ

**結果: 合格**(2026-12-31)

`spike/rattle/counter` で確認した。

```rattle
pub fn take(&mut self) -> Option<u64>
    ensures { specs.Taken self.old self.new result }
{
    if self.next == u64::MAX {
        None
    } else {
        let taken = self.next;
        self.next = taken + 1;
        Some(taken)
    }
}
```

- **義務。** Rattle の `+` は実行時に検査されない。あふれないことが証明義務になる。ここではゴール `overflow_add-next : (fields_of-self.next + 1) < (2 ^ 64)` である。
- **定型。** 加算の前に上限と比べる。ゴールは既定のタクティクが分岐の条件から解く。手で書く証明はない。
- **別の書き方。** `take_checked` は、ライブラリの `checked_add` を使って同じ契約を満たす。こちらにはあふれのゴールがなく、`checked_add` の契約(結果が `Some` なのは和が 2^64 未満のとき、かつそのときだけ)から契約が出る。
- **契約。** `specs.Taken` は、番号が残っていれば現在の番号を返して1つ進み、尽きていれば `None` を返して何も変えないことを述べる。折り返して再利用しないことは、ここから出る。
- **否定的な確認。** 4通りを拒否した。2つ進める、上限との比較を誤る、進め忘れる、仕様から「1つ進む」を外す。比較を誤った写しでは、タクティクが反例つきでゴールを残した。

      goal overflow_add-next, line 36 : (fields_of-self.next + 1) < (2 ^ 64)
        -- change the statement, or bring in a hypothesis that rules out the values shown — `grind_qf`: the goal does not follow.

枯渇を検知した後の Runtime の停止手順(設計書 §7.6)は、ここでは扱っていない。

## 項目7: AnTT 単体での遷移関数、不変条件、有界待ち

**結果: 合格**(2026-12-31)

`proofs/src/Spike.antt` に Core Semantics の縮小版を書き、実行 [52867968378](https://github.com/tk42/uar/actions/runs/52867968378)(コミット `4a26fb0`)で確認した。52宣言がすべて受理され、検査時間は 0.89 秒だった。

モデルの範囲。

- ワーカーは2つ(`wa`、`wb`)。状態は実行キュー(`List Worker`)と、ワーカーごとの Mailbox(`Worker → List ℕ`)。
- 入力は `inject w m`(ホストからの投入)と `tick`。`inject` は Mailbox の末尾にメッセージを足し、Mailbox が空だったワーカーをキューの末尾に入れる。`tick` はキューの先頭のワーカーにメッセージを1つ処理させ、まだ残っていれば末尾に戻す。
- 遷移関数は `step : Input → State → State`、入力列の実行は `run`。

証明した主張。

| 定理 | 内容 | Core Semantics との対応 |
| --- | --- | --- |
| `reachable-inv` | 初期状態から任意の入力列で到達する状態で、各ワーカーは Mailbox が空でなければキューにちょうど1回現れ、空なら現れない | I-6 の縮小版(Created 段階を除く) |
| `bw1` | 自分より前に k 個のワーカーが並んでいるワーカーは、tick をちょうど k 回含む任意の入力列(間に `inject` が何回入ってもよい)の後、キューの先頭にいる | BW-1 |
| `bw1-runs` | 上に加えて不変条件が成り立つなら、次の tick は空振りにならず、そのワーカーがメッセージを1つ処理する | BW-1 と I-6 の組み合わせ |

確認できたこと。

- **遅いカーネルでの再検査。** `reachable-inv`、`bw1`、`bw1-runs`、`demo-log` のすべてで `antt-core --show` が `passed` を返した。公理なし、ネイティブコードに依存した項目は 0。
- **変異テスト。** `tests/negative/antt/mutants.sh` は、モデルや仮定を1か所だけ壊した写しを6通り作り、AnTT がすべて拒否すること(終了コード 1)と、壊していない写しを受理することを確かめる。壊し方は、評価の期待値の誤り、常にキューへ戻す、決して戻さない、投入してもキューに入れない、メッセージを消費しない、tick の回数を1つ減らす、の6つ。6つとも拒否された。これは、証明がモデルの該当箇所に実際に依存していることの確認である。変異後の主張が偽であることの証明ではない。
- **書きやすさ。** 最初に書いた版が修正なしで受理された。再帰は構造的再帰だけで済み、fuel や整礎帰納法は使っていない。

この結果が示していないこと。Phase 1 で改めて確かめる。

- ワーカーを2つに固定し、ワーカーについての場合分けをすべて書き下している。任意個のワーカーや監視ツリーでは、判定可能な等号を持つ一般の型と、標準ライブラリの `Mem`、`Nodup`(いずれも命題切り詰めを伴う)を使う証明になる。その書きやすさは未確認である。
- 通し番号、世代、カウンタ枯渇、停止手順、監視、watch、Outbox は含めていない。算術の証明(`omega`)も使っていない。
- BW-2 と BW-3 は対象外である。

### タクティクの試行

手書きの場合分けをタクティクで置き換えられるかを、スパイク用のブランチで試した(実行 [52867743307](https://github.com/tk42/uar/actions/runs/52867743307)、[52867842038](https://github.com/tk42/uar/actions/runs/52867842038)。`docs/design-v0.2` には取り込んでいない)。

- `grind` と `grind_qf` は、プロジェクトファイルに `"native-extensions": ["nat"]` がないと使えない(`TacticRefused`)。
- 有効にすると、場合分けだけで済む補題は1行で通った。8節で書いた `inject-inv` と12節で書いた `tick-inv` は、どちらも `grind_qf (count-snoc v q w, h v, h w)` の形で受理された。
- 帰納法が要る補題(`count-snoc`)は `grind` では通らなかった。帰納法は手で書く。
- 拡張を有効にすると、検査の一部がネイティブコードの答えに依存する(この試行では4項目)。手書きの版は依存が 0 である。

Phase 1 での扱いは、次のようにする。モデルの定義と定理の主張は拡張なしで書ける形に保つ。証明でタクティクを使うかどうかは、場合分けの量が手書きで保てなくなった時点で決め、使う場合は遅いカーネルの再検査が報告する「ネイティブコードに依存した項目数」を証明状況に記載する。

## 項目8: 契約から AnTT のモデル関数を参照する

**結果: 合格**(2026-12-31)

`spike/rattle/model` と `spike/rattle/model_lib` で確認した。参照には2つの段階があり、どちらも通った。

- **クレート自身の `specs/`。** 契約の中の `specs.名前` は、そのクレートの `specs/Lib.antt` が公開する AnTT の定義を指す。項目3〜6 の契約はすべてこの形である。ほかのクレートの `specs` も取り込める(項目4 と 5 は項目3 のモデル関数を使っている)。
- **外部の AnTT ライブラリ。** Phase 1 のモデル(`proofs/src`)を、そのまま Rattle の論理に加えられた。

      antt_library(name = "model_lib", jobs = 2)             # uar/model_lib/BUILD.bazel
      rattle_logic(name = "logic", libraries = {"//uar/model_lib": "uar"})
      rattle_library(name = "uar_model", logic = ":logic")

  `specs/Lib.antt` は `pub from uar.Uar.Types use front` のようにモデルの定義を取り込み、契約がそれを引く。

      pub fn first(items: &[u64]) -> Option<u64>
          ensures { result ≡ specs.front items.now }

      pub fn below(a: u64, b: u64) -> bool
          ensures { result ≡ specs.model_ltb a b }

  `front` と `ltb` は `proofs/src/Uar/Types.antt` の定義である。ビルドの中で、Bazel の AnTT が Phase 1 のモデルの全モジュール(`main` の `28edfc3` の時点)を検査した。
- **証明。** 実装とモデル関数の一致は手で書いた(`proofs/Lib.antt`、補題3つ、約25行)。場合分けと帰納法である。
- **否定的な確認。** 3通りを拒否した。先頭でなく末尾の要素を返す、`<` を `<=` にする、仕様で別のモデル関数(`eqb`)を引く。

分かったこと。Phase 2 でモデルと実装をつなぐときに効く。

- **数の型が違う。** Rattle の契約が見る数は AnTT のネイティブな自然数(`Prim.Native.Nat`)である。Phase 1 のモデルは標準ライブラリの単項の自然数(`std.Nat`)で書いてあり、これは別の型である。列、`Option`、`Bool` は同じ型(`std.List` など)なので、`front` はそのまま使えた。`ltb` には変換を挟んだ(`model.ltb (to_unary a) (to_unary b)`)。数を扱うモデル関数ごとに、変換を通した一致の補題(帰納法)が要る。標準ライブラリの `native.Bridge` に同じ変換 `to_ℕ` と、加減乗、順序についての準同型の補題がある。ただし `to_ℕ` は外から展開できないので、スパイクでは変換を自分で書いた。モデルをネイティブな自然数へ移す案(`docs/phase1.md` §4)の判断材料になる。
- **ルートのモジュールの公開。** `proofs/src/Lib.antt` の `mod Uar` は非公開で、ほかのライブラリから `uar.Uar.…` を参照できない。スパイクでは、VM へ写した側で `pub mod Uar` に書き換えた(`spike/rattle/vm.sh`)。`proofs/` は変えていない。Phase 2 で接続するときは、この1行を公開にする。
- **`unfoldable` な定義。** 既定のタクティクには中身が見えない。手で書く補題に `unfolding 名前` の行を付ける。
- **最初のビルドの時間。** `antt_library` の規則は、Bazel でビルドした AnTT を使う。ブートストラップはこれをビルドしていなかったので、最初のビルドは28分25秒かかった(2 vCPU)。`rustc` は一時 5 GiB のメモリを使った。モデルを書き換えた後の再検査は約1分だった。

この結果が示していないこと。示したのは、モデルの定義を契約から引いて証明できるという仕組みである。Kernel の操作をモデルの遷移関数(`Spec` を引数に取る `Uar.Step`)に対して述べることは、まだしていない。その証明の量は測っていない。

## 項目9: モデルの具体的な入力での評価

**結果: 合格**(2026-12-31)

同じ実行 [52867968378](https://github.com/tk42/uar/actions/runs/52867968378) で、2通りの方法で確認した。

入力は `[ inject wa 1, inject wb 2, inject wa 3, tick, tick, tick, tick ]`。

- **定理として。** `demo-log : log demo init ≡ [ ran wa 1, ran wb 2, ran wa 3, idle ]` が `refl` で受理された。ワーカー間は Round Robin、Mailbox 内は先入れ先出しで、キューが空になった後の tick は idle になる。
- **コマンドで。** `antt nf src/Spike.antt demo-events` が正規形を出力した。

      ran wa (suc zero) ∷ ran wb (suc (suc zero)) ∷ ran wa (suc (suc (suc zero))) ∷ idle ∷ []

分かったこと。

- 評価する項は宣言として置き、評価に必要な定義をその宣言の `unfolding` 行に列挙する。
- 標準ライブラリの `ℕ` は単項表現で、出力も `suc (suc zero)` の形になる。差分テストで期待値として使うときは、この出力を読み取る処理が要る。大きな数(通し番号や時刻)を含む入力での評価時間は測っていない。
- 出力には「キャッシュにある検査済みの項目を信頼している」という注記が付く。期待値の生成に使う場合、その実行の中で先に `antt check` を通しておく。

## 次に行う項目

合否表の9項目はすべて合格した。§14.2 の縮退は、どれも発動していない。

Rattle を使う項目で確かめていない点は、各節の末尾に書いた。まとめると次のとおり。

- リングバッファを自分で書く場合の証明の量(項目3)。
- 複数のワーカーを持つ Kernel、init、Drop の停止性(項目4)。
- 子ごとの宣言から作るアドレス、`Pid<M>`、`Wire` から `M` への射影(項目5)。
- Kernel の操作を Phase 1 のモデルの遷移関数に対して述べる証明と、その前提になる数の表現の選択(項目8)。

VM `rattle-build` は、マシンタイプ `e2-standard-2` のまま停止してある。使い方は `infra/gcp/README.md` にある。

Phase 1(Core Semantics 全体の AnTT モデル)は並行して進めている。状況は `docs/phase1.md` にある。
