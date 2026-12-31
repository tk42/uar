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
| 10 | 検証済みの核と入出力の殻を1つの実行ファイルにし、別のプロセスから枠付きの標準入出力で駆動できる | **合格** | 下記「項目10」 |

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

## 項目10: プロセスの境界

**結果: 合格**(2026-12-31)

この項目は、項目1〜9 の後に足した。確かめたのは、Rattle で書いて証明した核と、証明の対象にならない入出力のコードを1つの実行ファイルにできるか、その実行ファイルを別のプロセス(例: Python)が駆動できるか、である。

`spike/rattle/port`、`portd`、`porthost`、`portffi`、`portext` で確認した。VM、上流のコミット、ビルドの手順は項目3〜6、8 と同じである。依存を持つクレートの取り込みは、後から `portnet` で確かめた(下記「追試」)。

### 核と枠

核(`port/`)は、有界 FIFO(項目3)2つで作った最小のものである。クレート全体が `#![total]` で、入出力をしない。

```rattle
pub fn inject(&mut self, message: u64) -> Result<(), u64>
    ensures moved { (result, self.new.inbox) ≡ specs.push self.old.inbox message }
    ensures kept { self.new.outbox ≡ self.old.outbox }

pub fn tick(&mut self) -> bool
    ensures { (result, (self.new.inbox, self.new.outbox)) ≡ specs.tick self.old.inbox self.old.outbox }

pub fn drain(&mut self) -> Option<u64>
    ensures moved { (result, self.new.outbox) ≡ specs.pop self.old.outbox }
    ensures kept { self.new.inbox ≡ self.old.inbox }

pub fn answer(core: &mut Core, request: [u8; 9]) -> [u8; 13]
```

`tick` は inbox の最古のメッセージを1つ outbox へ運ぶ。`answer` は要求の枠1つを解釈して核を呼び、応答の枠を作る。`answer` に契約は付けていない。付いているのは `#[total]`(パニックしない、止まる、入出力をしない)だけである。手で書いた証明はない。

枠は、4バイトの長さ(ビッグエンディアン)と、その長さの中身である。中身は要求も応答も9バイトで、要求は操作(1バイト。inject、tick、drain、3つを1往復で行う round)と値(8バイト)、応答は結果(1バイト)と値(8バイト)である。入力が終われば終了コード 0、長さが9でない枠には 2、中身の途中で入力が終われば 3 で終わる。

### 1つの実行ファイルにする3つの形

3つとも作ってビルドし、同じ駆動プログラム(`portd/drive.py`)で動かした。

| 形 | クレート | `main` | 入出力 | 実行ファイル |
| --- | --- | --- | --- | --- |
| Rattle だけ | `portd/` | Rattle | Rattle の `std::io` | 129,272 バイト、静的リンク |
| (a) Rust の `main` が Rattle のライブラリを呼ぶ | `porthost/` | Rust | Rust | 4,759,040 バイト、動的リンク |
| (b) Rattle の `main` が外部の Rust を呼ぶ | `portffi/` | Rattle | Rust | 4,722,624 バイト、動的リンク |

3つとも可能だった。契約と証明の扱いは形ごとに違う。

**Rattle だけ。** 外部のコードが無いので、定理と verdict が実行ファイルまで届く。

    $ spike/rattle/vm.sh build //uar/port:uar_port //uar/portd:uar_portd
    INFO: Build completed successfully, 15 total actions

- 枠を読み書きする `fill`、`emit`、`main` は `#[unconfined]` で書いた。何を読み何を書くかの契約は持たない。枠の読み書きが正しいことは証明していない。信頼する宣言は要らない。
- 行う操作の上限は検査できた。`specs/Allows.antt` の表で、`fill` のシステムコールは read だけ、`emit` は write だけ、ほかの関数はシステムコールなしと決めた。呼ぶ側に表があると、呼ばれる側のクレートにも表が要る。そのため `port/` と `fifo/` に「システムコールなし」の表を足した。この表のゴールは既定のタクティクが解いた。
- `main` の上限は `main` の `spec` に書く。これはプログラムの verdict に入る。

      fn main() -> u8
          spec {
              λ run. limited_to
                (λ _. call_named "read" ∪ call_named "write" ∪ maps_pages ∪ unmaps_pages ∪ futexes ∪ runs_out_of_heap ∪ panics)
                this-clauses run
          }

  ランタイムのもの(終了など)を除けば、システムコールは read と write だけ、という主張である。`fill` と `emit` の上限が `main` の上限に収まるというゴール3つは、`proofs/Lib.antt` で名前を挙げて `grind_qf` に解かせた。
- 上限にパニックが入っているのは、`fill` と `emit` がパニックしないことを証明していないからである。パニックを外すとビルドは拒否された。
- この形では Rust のクレートを使えない。

**形(a)。** 上流の規則 `rattle_exports`、`rust_binary`(`link_deps`)、`rattle_join` を使う(`porthost/BUILD.bazel`)。

    $ bazel build //uar/porthost:uar_porthost          # ライブラリ。証明を検査する
    INFO: Build completed successfully, 9 total actions
    $ bazel build //uar/porthost:uar_porthost_rust     # Rust の main と結合した実行ファイル
    INFO: Build completed successfully, 14 total actions

- Rattle の側は、核を `#[unsafe(no_mangle)] pub extern "C" fn` で外に出すライブラリである(`porthost/src/lib.rt`、22行)。このライブラリは証明つきでビルドできた(`uar_porthost.theorem`、`uar_porthost.typing`)。信頼する宣言は要らない。`main` を持たないので、`#[global_allocator]` を自分で置く。
- Rust の側は、同じ関数を `unsafe extern "C"` で宣言して呼ぶ(`porthost/host.rs`)。2つの宣言が合っていることは、どの検査も見ない。上流の文書によれば、外から渡された値が型の不変条件や `requires` を満たすことも検査されない。
- **結合した実行ファイルに verdict は付かない。** 出力は `uar_porthost_rust.unproved` である。
- **結合した実行ファイルだけをビルドしても、証明は検査されない。** 核の `tick` を誤った内容に書き換えた写しで確かめた。

      $ bazel build //uar_mut/porthost:uar_porthost_rust      # 結合した実行ファイルだけ
      INFO: Build completed successfully, 19 total actions
      $ bazel build //uar_mut/porthost:uar_porthost           # ライブラリ
      error: `impl-Core-tick` has goals that its tactic doesn't prove
      ERROR: Build did NOT complete successfully

  この形を使うなら、ライブラリのターゲットを必ず一緒にビルドする。

**形(b)。** Rattle の `extern "Rust"` ブロックで外部の関数を宣言し、`rust_deps` で Rust のライブラリを渡す(`portffi/`)。

    unsafe extern "Rust" {
        #[rust_name = "fill"]
        safe fn fill(buffer: &mut [u8]) -> bool;
        #[rust_name = "emit"]
        safe fn emit(reply: &[u8]) -> bool;
    }

- **信頼する宣言が要る。** `rattle_binary` に `axioms = ["uar_portffi"]` を書く。これは、このクレートの外部関数の契約を公理として受け入れるという宣言である。外すとビルドは拒否された(`uar_portffi calls foreign code, so it needs either foreign axioms or proved = False`)。
- **verdict は条件付きになる。** ビルドは公理を並べて出力し、`uar_portffi.verdict.axioms` にも書く。

      note: this verdict is conditional: the program's MIR keeps `main`'s contract if these axioms hold
      axiom uar_portffi::fill, of the symbol `rattle_shim_uar_5fportffi_3a_3afill_bae269c6bd014a08`
      axiom uar_portffi::emit, of the symbol `rattle_shim_uar_5fportffi_3a_3aemit_0df92d4b6d74b81d`
      Each also says that what it gives is valid at its type, and that it doesn't exit unless it is unconfined.
      No theorem covers the executable. It also trusts the backend, the link, libc and all other code in the image.

  ここでは外部関数に契約を書いていない。公理は「型に合う値を返す」と「プロセスを終了させない」だけである。契約を書けば、それも公理になる。
- **核の証明はビルドの中で検査される。** 上と同じ誤った核の写しで `//uar_mut/portffi:uar_portffi` をビルドすると、`impl-Core-tick` のゴールで拒否された。
- 宣言と Rust の関数の型が合うことは、上流の文書によれば、Rattle が生成する Rust の関数(`uar_portffi.shims.rs`)を rustc が検査する。型を誤らせて確かめてはいない。

まとめると、証明がビルドで必ず検査されるのは「Rattle だけ」と形(b)である。形(a)は Rust の自由度が最も高いが、実行ファイルについての保証は無く、証明の検査はライブラリのターゲットをビルドするかどうかに掛かる。

### 外部のクレートの取り込み

上流のワークスペースに無い crates.io のクレートを1つ(`byteorder` 1.5.0、依存なし、ビルドスクリプトなし)取り込み、形(a)と形(b)の両方でビルドとリンクができた(`portext/`)。

    http_archive(
        name = "uar_byteorder",
        build_file = "//uar/portext:byteorder.BUILD.bazel",
        sha256 = "1fd0f2584146f6f2ef48085050886acf353beff7305ebd1ae69500e27c67f64b",
        strip_prefix = "byteorder-1.5.0",
        type = "tar.gz",
        urls = ["https://static.crates.io/crates/byteorder/byteorder-1.5.0.crate"],
    )

- 配布物を `http_archive` で取得し、チェックサムで固定する。ビルドの規則(`rust_library`)は `byteorder.BUILD.bazel` に手で書いた。
- この宣言は `portext/external.MODULE.bazel` に置き、上流の `MODULE.bazel` の末尾から `include("//uar/portext:external.MODULE.bazel")` で読ませる。この1行は `vm.sh sync` が足し、ファイルが無くなれば外す。上流のファイルへの変更はこの1行だけである。測定の後、VM の `MODULE.bazel` は元に戻してある。
- Rust の側は `deps = ["@uar_byteorder//:byteorder"]` と書く。形(b)では `rust_deps` に渡す `rust_library` の依存にすればよい。

      $ bazel build //uar/portext:uar_portext //uar/portext:uar_portext_rust
      INFO: Build completed successfully, 27 total actions

  どちらの実行ファイルも、`drive.py` の確認をすべて通った(終了コード 0)。枠の長さの解釈に `byteorder` を使っている。
- 上流の `.bazelrc` はアクションのネットワークを止めている(`--sandbox_default_allow_network=false`)。取得はリポジトリの規則の中で行われるので、これには掛からなかった。

### 往復の遅延

条件。VM `rattle-build`、`e2-standard-2`(2 vCPU、Intel Xeon 2.20 GHz、8 GiB)、Ubuntu 24.04.5、カーネル `7.0.0-1022-gcp`。駆動プログラムと実行ファイルは同じ VM で動かした。ほかに負荷は掛けていない。各 100,000 往復で、その前に 1,000 往復を捨てている。1往復は、13バイトの要求を書いてから13バイトの応答を読み終えるまでである。

**標準入出力、Python から駆動**(`portd/drive.py`、Python 3.12.3、バッファなしのパイプ)。単位はマイクロ秒。

| 形 | 1枠で inject、tick、drain(中央値 / p99 / p99.9 / 最大) | 3枠で inject、tick、drain の順(同) |
| --- | --- | --- |
| Rattle だけ(`uar_portd`) | 25.0 / 43.8 / 161.5 / 1186.0 | 73.8 / 113.2 / 262.7 / 1160.1 |
| 形(a)(`uar_porthost_rust`) | 23.8 / 46.1 / 201.0 / 2428.3 | 71.0 / 172.7 / 323.6 / 1287.1 |
| 形(b)(`uar_portffi`) | 24.4 / 48.5 / 184.5 / 708.0 | 72.1 / 150.1 / 303.1 / 654.1 |
| 形(a)と外部のクレート(`uar_portext_rust`) | 24.3 / 48.2 / 180.5 / 469.5 | 71.6 / 143.8 / 291.6 / 883.5 |
| 形(b)と外部のクレート(`uar_portext`) | 24.3 / 49.4 / 188.0 / 470.3 | 71.8 / 137.5 / 290.7 / 1159.9 |

**標準入出力、C から駆動**(`portd/drive.c`、`gcc -O2`)。1枠の往復だけ。

| 形 | 中央値 / p99 / p99.9 / 最大 |
| --- | --- |
| Rattle だけ | 22.0 / 45.2 / 183.2 / 584.4 |
| 形(a) | 21.0 / 43.4 / 178.8 / 541.2 |
| 形(b) | 21.3 / 50.9 / 199.5 / 528.4 |

**127.0.0.1 のソケットと、プロセスの中の1周期**(`uar_portext_rust tcp 100000`、形(a))。同じプロセスの別スレッドが相手になり、届いた13バイトをそのまま返す。主スレッドは1周ごとに、枠を相手に送って返りを読み(ソケットの往復)、その枠を核に渡す(プロセスの中の1周期。inject、tick、drain)。`TCP_NODELAY` を付けた。3回の実行の値を並べる。

| 測ったもの | 中央値 | p99 | p99.9 | 最大 |
| --- | --- | --- | --- | --- |
| ソケットの往復 | 35.99 / 36.09 / 35.89 | 65.97 / 63.30 / 63.99 | 211.06 / 204.78 / 211.66 | 511.93 / 1769.00 / 647.90 |
| プロセスの中の1周期 | 0.29 / 0.30 / 0.23 | 0.70 / 0.67 / 0.64 | 5.27 / 3.73 / 3.48 | 174.48 / 163.73 / 125.58 |

読み取れること。

- 標準入出力の往復は、どの形でも中央値が約 21〜25 マイクロ秒、p99 が約 40〜50 マイクロ秒で、目安の1ミリ秒を大きく下回る。形による差は、実行ごとのばらつきより小さい。
- Python と C の差は中央値で約3マイクロ秒である。時間の大半は、駆動の言語ではなく、パイプでの2つのプロセスの切り替えにある。
- 最大値は実行ごとに大きく変わる。0.4〜2.4 ミリ秒の範囲で、形を変える前の実行では3枠の往復で約6ミリ秒が2回出た。1ミリ秒を保証できるとは言えない。
- プロセスの中の1周期は中央値が約 0.3 マイクロ秒である。Rust から Rattle への呼出し1回と、時刻の取得2回を含む。ソケットの往復の約100分の1である。
- 値は実行の時点でも変わる。殻を今の形にする前の「Rattle だけ」のバイナリでは、Python からの1枠の往復で中央値 14.8 マイクロ秒、p99 39.5 マイクロ秒だった。

### 否定的な確認

`mutants.sh` に13通りを足し、すべて拒否された。全体では44通りになった(`refused 44, accepted 0`、所要6分12秒)。

- **核(7通り)。** outbox が満杯でも運ぶ、運んだものを inbox に戻す、運んだのに false を返す、inbox から取り出す、outbox に入れる、仕様で「運べなかった」を true にする、`answer` が未知の操作でパニックする。最後のものは `#[total]` が拒否した。
- **操作の上限(5通り)。** `fill` が眠る(ゴール `sleep-effects`)、`emit` が標準入力を読む(`read-effects`)、表で `emit` を read だけにする(`write_all-effects`)、`main` が眠る(`sleep-allowed`)、`main` の上限からパニックを外す。
- **信頼する宣言(1通り)。** 形(b)で `axioms` を外す。

### 浮動小数点

`f64` は Rattle のコードで使える。契約からは `Float` という値に見え、演算は `float_mul binary64` のような論理の関数になる。VM 上の使い捨てのクレートで確かめた(リポジトリには入れていない)。

- `f64` の四則演算には「結果が NaN でない」というゴールが付く。引数が NaN でありうるので、`x * 0.5` や `a / b` のゴール(`NotNan (float_mul binary64 args.x …)`)は既定のタクティクでは解けず、ビルドは拒否された。
- `std::num::MaybeNan<f64>` どうしの除算と、`f64` の比較は、証明なしでビルドできた。
- 上流の文書によれば、このゴールが付くのは演算子と `f64::sqrt` だけである。NaN でないことの証明の例は上流の `tests/programs/quadratic/roots` にある。その証明を自分で書くことは試していない。

### 追試: 依存を持つクレートと、TLS の上の WebSocket

上の確認で取り込んだクレートは、依存もビルドスクリプトも持たないもの1つだった。殻が実際に使うのは、依存の多いクレートである。そこで、TLS の上の WebSocket のクライアントを形(b)の実行ファイルに入れられるかを確かめた(`spike/rattle/portnet`、2026-12-31)。入れられた。

**取り込みの方法。** rules_rust の crate_universe を使った。上流のワークスペースは rules_rust 0.74.0 に依存しており、crate_universe はその中にある。上流自身は crate_universe を使っていない。AnTT が使う15個のクレートの規則を、`bazel/antt_src.bzl` に手で書いている。

    crate = use_extension("@rules_rust//crate_universe:extensions.bzl", "crate")
    crate.from_cargo(
        name = "uar_crates",
        cargo_lockfile = "//uar/portnet:Cargo.lock",
        manifests = ["//uar/portnet:Cargo.toml"],
        supported_platform_triples = ["x86_64-unknown-linux-gnu"],
    )
    use_repo(crate, "uar_crates")

- この宣言は `portnet/crates.MODULE.bazel` に置き、項目10 と同じ `include` の1行で上流の `MODULE.bazel` から読ませる。上流のファイルへの変更はこの1行である。Bazel は `MODULE.bazel.lock` も書き換えた(989行の追加)。測定の後、どちらも `git checkout` で元に戻した。
- `portnet/Cargo.toml` に直接使うクレートを5つ書いた(`tokio`、`tokio-tungstenite`、`tungstenite`、`rustls`、`futures-util`)。`Cargo.lock` は、VM 上で Bazel のツールチェーンの cargo に `cargo generate-lockfile` を実行させて作った。72個のパッケージの版を固定している。
- crate_universe は、このうち `x86_64-unknown-linux-gnu` で使う53個を crates.io から取得し、クレートごとのビルドの規則を生成した。規則を手で書いたものは無い。注釈や上書きも要らなかった。
- 実行ファイルにリンクされるライブラリは44個である。ほかは、ビルドスクリプトと手続きマクロが使う。

  | 種類 | クレート |
  | --- | --- |
  | 主なもの | `tokio` 1.55.1、`tokio-tungstenite` 0.26.2、`tungstenite` 0.26.2、`rustls` 0.23.49、`tokio-rustls` 0.26.6、`rustls-webpki` 0.103.17、`ring` 0.17.14、`futures-util` 0.3.34、`mio` 1.2.6、`socket2` 0.6.7、`libc` 0.2.192 |
  | ビルドスクリプトを持つもの(10個) | `generic-array`、`getrandom`、`httparse`、`libc`、`proc-macro2`、`quote`、`ring`、`rustls`、`thiserror`、`zerocopy` |
  | 手続きマクロ(1個) | `thiserror-impl` 2.0.28 |

- `ring` のビルドスクリプトは C とアセンブリをコンパイルする。VM の gcc で通り、29個のオブジェクトを持つ `libring_core_0_17_14_.a` ができた。VM に cmake、nasm、clang は無い。
- crate_universe は、クレートのほかに次のものも取得した。生成に使うビルド済みのバイナリ `cargo-bazel`(rules_rust のリリースの配布物。取得先とチェックサムは rules_rust の `crate_universe/private/urls.bzl` にある)。`Cargo.toml` を読むための安定版の Rust(cargo 1.98.0)。rules_rust 自身が使うクレート(59個のリポジトリ)。

      $ bazel build @uar_crates//:rustls @uar_crates//:tokio-tungstenite @uar_crates//:tokio @uar_crates//:futures-util @uar_crates//:tungstenite
      INFO: Elapsed time: 317.122s, Critical Path: 192.16s
      INFO: Build completed successfully, 298 total actions
      $ bazel build //uar/portnet:all
      INFO: Elapsed time: 89.597s, Critical Path: 63.00s
      INFO: Build completed successfully, 26 total actions

  どちらも最初の試行で通った。rustc の警告が1つ出た。`rustls::crypto::ring::default_provider` は非推奨である、という内容である(`no support for post-quantum algorithms`)。

**実行ファイル。** `main` と核は Rattle、ネットワークは外部の Rust(`portnet/net.rs`)である。核は `port/` をそのまま使う。

    unsafe extern "Rust" {
        #[rust_name = "open"]
        safe fn open() -> bool;
        #[rust_name = "take"]
        safe fn take(buffer: &mut [u8]) -> u8;
        #[rust_name = "give"]
        safe fn give(reply: &[u8]) -> bool;
    }

- `open` は、環境変数で渡された接続先に TLS でつなぎ、WebSocket の握手をして、スレッドを1つ起こす。そのスレッドが tokio のランタイム(スレッド1つの形)を持ち、ソケットを読む。
- `take` は主スレッドで次のメッセージを待つ。読むスレッドがチャネルに入れたものを受け取る。`main` はそれを核に渡し(`answer`。inject、tick、drain)、`give` で応答を返す。`give` は、送る側のタスクへチャネルで渡す。
- 核と `main` は主スレッドだけで動く。Rust のスレッドは Rattle のコードを呼ばない。
- 実行ファイルは 8,479,440 バイトで、動的リンクである(libc と libgcc_s)。
- 公理は外部関数ごとに1つで、3つである。契約は書いていない。

      note: this verdict is conditional: the program's MIR keeps `main`'s contract if these axioms hold
      axiom uar_portnet::open, of the symbol `rattle_shim_uar_5fportnet_3a_3aopen_4f90ca16467f44a1`
      axiom uar_portnet::take, of the symbol `rattle_shim_uar_5fportnet_3a_3atake_e1a97ce43d0ccd36`
      axiom uar_portnet::give, of the symbol `rattle_shim_uar_5fportnet_3a_3agive_c41cd24d50bd4f93`
      Each also says that what it gives is valid at its type, and that it doesn't exit unless it is unconfined.
      No theorem covers the executable. It also trusts the backend, the link, libc and all other code in the image.

**動作の確認。** 相手のサーバ(`portnet/drive.rs`)も同じクレートで書いた。127.0.0.1 の空いているポートで待ち、実行ファイルを子プロセスとして起動する。証明書は VM 上で `portnet/certs.sh` が作る(認証局と、それが署名したサーバの証明書。有効期間は2日)。外部への接続はしていない。

    $ bazel-bin/uar/portnet/drive bazel-bin/uar/portnet/uar_portnet /tmp/uar-portnet-certs 100000
    ...
    ok   unknown operation: (255, 0)
    note the connection is secured with TLSv1_3 TLS13_AES_256_GCM_SHA384
    ok   threads of the child: ["uar-portnet", "uar_portnet"]
    ok   exit status when the connection closes: Some(0)
    ok   exit status for a message of another length: Some(2)
    ok   handshake under another authority fails: true
    ok   exit status when the server is not trusted: Some(5)

- 確認は20個で、すべて通った。核の応答の14個は `drive.py` と同じ内容である。
- 子プロセスのスレッドは2つだった(`/proc` から読んだ)。主スレッドと、`open` が起こしたスレッドである。
- サーバの証明書に署名していない認証局だけを信頼させると、TLS の握手は失敗し、実行ファイルは終了コード 5 で終わった。証明書の検証は働いている。

**遅延。** 条件は項目10 と同じ VM(`e2-standard-2`、2 vCPU、カーネル `7.0.0-1022-gcp`)で、サーバと実行ファイルを同じ VM で動かした。動くスレッドは3つ(サーバ、子プロセスの主スレッド、子プロセスのネットワークのスレッド)で、vCPU は2つである。各 100,000 往復で、その前に 1,000 往復を捨てている。1往復は、サーバが9バイトの要求を WebSocket のバイナリのメッセージで送ってから、13バイトの応答を読み終えるまでである。TLS 1.3、`TCP_NODELAY` を両側に付けた。単位はマイクロ秒。3回の実行の値を並べる。

| 測ったもの | 中央値 | p99 | p99.9 | 最大 |
| --- | --- | --- | --- | --- |
| 1つのメッセージで inject、tick、drain | 85.3 / 84.6 / 84.5 | 213.9 / 158.1 / 127.8 | 435.9 / 303.0 / 260.1 | 1681.0 / 1466.9 / 693.0 |
| 3つのメッセージで inject、tick、drain の順 | 257.4 / 255.4 / 257.2 | 463.6 / 394.2 / 415.8 | 849.2 / 570.5 / 647.2 | 3168.0 / 2760.8 / 4174.0 |

- これは境界だけの測定である。核は FIFO 2つで、相手は同じ VM の上にある。ネットワークの遅延も、アプリケーションの処理も入っていない。
- 1往復は、子プロセスの中のスレッドの受け渡しを2回含む(読むスレッドから `main`、`main` から送るタスク)。項目10 のソケットの往復(TLS も WebSocket も無く、中央値が約36マイクロ秒)の2倍強である。
- 中央値は実行の間で安定していた。裾は安定していない。この3回より前の4回の実行を含めると、1つのメッセージの往復の p99 は 123〜214 マイクロ秒、最大は 0.7〜4.0 ミリ秒だった。3つのメッセージの往復では最大 12.0 ミリ秒が1回出た。1ミリ秒を保証できるとは言えない。

**否定的な確認。** `mutants.sh` に2通りを足し、すべて拒否された。全体では46通りになった(`refused 46, accepted 0`、所要5分53秒)。

- **核を誤らせた写しの上でのビルド。** `port/` の `tick` を誤らせた写しと、それに依存を向け直した `portnet/` の写しを作り、`portnet/` の側をビルドする。`impl-Core-tick` のゴールで拒否された。書き換えていない写しは同じ手順でビルドできた(`Build completed successfully, 34 total actions`)。依存の多い外部のクレートを足しても、核の証明はこの実行ファイルのビルドの中で検査される。
- **信頼する宣言。** `axioms` を外すと拒否された(`uar_portnet calls foreign code, so it needs either foreign axioms or proved = False`)。

**別の暗号の実装。** rustls の既定の実装は `aws-lc-rs` で、`ring` を使う関数は非推奨になっている。VM 上の使い捨ての写しで、`rustls` の機能を `aws_lc_rs` に替えて同じ実行ファイルを作った(リポジトリには入れていない)。`aws-lc-rs` 1.20.0 と `aws-lc-sys` 0.48.0 が取り込まれ、ビルドスクリプトは cmake なしで `libaws_lc_0_48_0_crypto.a`(15,206,836 バイト)を作った。実行ファイルは 12,463,888 バイトで、20個の確認をすべて通った。2回の実行で、1つのメッセージの往復は中央値 88.9 / 89.4、p99 136.5 / 131.9、最大 1548.2 / 1744.7 マイクロ秒だった。

**確かめていないこと。**

- 外部のサーバへの接続。接続したのは 127.0.0.1 だけである。公開の認証局の証明書を信頼の元にする形(`webpki-roots` や OS の証明書)は使っていない。
- 再接続、ping と pong、大きなメッセージ、分割されたメッセージ、流入の制御。チャネルは上限なしで書いた。閉じる手順も簡略で、実行ファイルは閉じる側の応答を送り終える前に終わる。
- Rust のスレッドから Rattle のコードを呼ぶ形。複数のスレッドを持つ tokio のランタイム。
- 外部の Rust がパニックした場合の振る舞い。外部関数に契約を書いた場合の公理。
- `tokio-tungstenite` の新しい版。0.26.2 に固定した(取り込みの時点で 0.30.0 がある)。
- cmake、bindgen、システムのライブラリを要るクレート(例: `openssl-sys`)。
- ネットワークなしで再現できる形(クレートをリポジトリに置く `crates_vendor`)。取得したビルド済みの `cargo-bazel` を使わず、ソースから作る形。
- 何もキャッシュされていないマシンでのビルド時間。上の時間は、Rattle のツールチェーンがすでにビルドされている VM での値である。

### 確かめていないこと

- 枠の読み書きの正しさの証明。上流の例 `tests/programs/cat` のような入出力の契約(`io` の節)は書いていない。殻の正しさは `drive.py` の18個の確認だけに拠っている。
- `fill` と `emit` がパニックしないこと。`main` の上限から、ファイル記述子の番号までは絞っていない(`call_on "read" 0` の形)。
- C で書いた殻。`extern "C"` の取り込みと `cc_deps`、C の `main` は、上流の文書と例(`tests/ffi/`)を読んだだけで、ビルドしていない。
- 形(b)で外部関数に契約を書いた場合の公理の見え方と、形(b)での操作の上限。
- 形(a)の `rattle_library` に付けた `cc_deps = []` が必要かどうか。上流の例に合わせただけである。
- 依存を持つクレートの取り込みは、追試で確かめた(上記)。そこで確かめていないことは、追試の末尾に書いた。
- Rattle の標準ライブラリのソケット(`std::net::TcpStream`)。ソケットは形(a)の Rust の側でだけ開いた。
- 別のマシンとのソケットの往復、負荷が掛かった状態での遅延、複数のスレッドから核を呼ぶ形。別のプロセスとの往復は、追試で 127.0.0.1 について測った。
- 核は項目3 の FIFO 2つである。項目4 の Kernel を境界の内側に置くことは、まだしていない。

## 次に行う項目

合否表の10項目はすべて合格した。§14.2 の縮退は、どれも発動していない。

Rattle を使う項目で確かめていない点は、各節の末尾に書いた。まとめると次のとおり。

- リングバッファを自分で書く場合の証明の量(項目3)。
- 複数のワーカーを持つ Kernel、init、Drop の停止性(項目4)。
- 子ごとの宣言から作るアドレス、`Pid<M>`、`Wire` から `M` への射影(項目5)。
- Kernel の操作を Phase 1 のモデルの遷移関数に対して述べる証明と、その前提になる数の表現の選択(項目8)。
- 枠の読み書きの正しさの証明、C で書いた殻、Kernel を境界の内側に置くこと、外部のサーバへの接続と再接続、Rust のスレッドから Rattle のコードを呼ぶ形(項目10)。

VM `rattle-build` は、マシンタイプ `e2-standard-2` のまま停止してある。使い方は `infra/gcp/README.md` にある。

Phase 1(Core Semantics 全体の AnTT モデル)は並行して進めている。状況は `docs/phase1.md` にある。
