# Phase 0 の Rattle スパイク

設計書 §14.1 の項目3、4、5、6、8 と、プロセスの境界(項目10)を確かめるための小さな Rattle のクレート。結果は [docs/phase0.md](../../docs/phase0.md) にある。製品のコードではない。

| ディレクトリ | 項目 | 内容 |
| --- | --- | --- |
| `fifo/` | 3 | 不変条件付きの有界 FIFO。契約はモデル関数 `push` と `pop` で述べる |
| `kernel/` | 4 | `#[total]` な trait メソッドを `&mut Ctx` 付きでジェネリックに呼ぶ Kernel |
| `borrowed/` | 4 | 上の変形。`Ctx<'a>` が Kernel の一部への `&mut` を持つ |
| `demo/` | 4 | `kernel/` を実行ファイルにしたもの。終了コードが `drive` の結果になる |
| `addr/` | 5 | 幽霊型引数付きの `Addr<M>`、注入 trait、型付きの送信 |
| `counter/` | 6 | 折り返さないカウンタ |
| `model/` | 8 | 契約から Phase 1 の AnTT モデルの関数を参照する |
| `model_lib/` | 8 | Phase 1 のモデル(`proofs/src`)を Rattle の論理に加えるための Bazel パッケージ |
| `port/` | 10 | 境界の内側に置く核。`inject`、`tick`、`drain` と、要求の枠から応答の枠を作る `answer` |
| `portd/` | 10 | 核を標準入出力につなぐ殻を Rattle だけで書いた実行ファイル。駆動と測定の `drive.py`、`drive.c` |
| `porthost/` | 10 | 形(a)。核を C の呼出し規約で外に出すライブラリと、それを呼ぶ Rust の `main` |
| `portffi/` | 10 | 形(b)。Rattle の `main` が、Rust で書いた枠の読み書きを呼ぶ |
| `portext/` | 10 | 形(a)と形(b)に crates.io のクレートを1つ足したもの。形(a)は 127.0.0.1 のソケットでの測定も持つ |
| `portnet/` | 10 | 形(b)に、依存を持つクレートを足したもの。外部の Rust が TLS の上の WebSocket のクライアントになる。相手のサーバ `drive.rs` と、試験用の証明書を作る `certs.sh` |
| `negative/` | すべて | 誤った内容に書き換えたクレートが拒否されることの確認 |

クレートの構成は上流の決まりに従う。`src/` がコードと契約、`specs/` が契約から参照する AnTT の定義、`proofs/` が AnTT の証明である。

## ビルド

Rattle は x86-64 Linux でしか動かないので、VM `rattle-build`([infra/gcp/README.md](../../infra/gcp/README.md))で行う。VM の上流ワークスペース `~/src/rattle/rattle` の下に `uar/` として写し、上流の Bazel ワークスペースの一部としてビルドする。こうすると、ブートストラップで作ったコンパイラと、検査済みの標準ライブラリのキャッシュをそのまま使える。

手元の端末から、次の順に実行する。VM は起動しておく。

```sh
spike/rattle/vm.sh sync
spike/rattle/vm.sh build //uar/counter:uar_counter //uar/fifo:uar_fifo \
    //uar/kernel:uar_kernel //uar/borrowed:uar_borrowed //uar/addr:uar_addr \
    //uar/model:uar_model //uar/demo:uar_demo
spike/rattle/vm.sh sh 'bazel run //uar/demo:uar_demo; echo "exit status: $?"'
spike/rattle/vm.sh sh 'bash uar/negative/mutants.sh'
```

- `vm.sh sync` は、このディレクトリを VM の `uar/` へ写し、`proofs/src` を `uar/model_lib/src` へ写す。
- `bazel build` は証明の検査を含む。証明が1つでも通らなければ、ビルドは失敗する。
- `uar_demo` の終了コードは 2 になる(`main` の契約 `result ≡ 2`)。
- `//uar/model:uar_model` の最初のビルドは、Bazel が AnTT 本体をビルドするので約30分かかる(2 vCPU)。2回目からは速い。
- `mutants.sh` は、クレートを1か所ずつ誤った内容に書き換えてビルドし、すべて拒否されることを確かめる。1つでも受理されれば失敗する。ログは VM の `/tmp/uar-mutants/` に残る。

## プロセスの境界(項目10)

核と入出力の殻を1つの実行ファイルにする形を3つ作ってある。どれも、4バイトの長さ(ビッグエンディアン)を前に付けた枠を標準入力から読み、標準出力に返す。枠の中身は `portd/src/main.rt` の先頭にある。

```sh
spike/rattle/vm.sh sync
spike/rattle/vm.sh build //uar/port:uar_port //uar/portd:uar_portd \
    //uar/porthost:uar_porthost //uar/porthost:uar_porthost_rust \
    //uar/portffi:uar_portffi //uar/portext:uar_portext //uar/portext:uar_portext_rust
spike/rattle/vm.sh sh 'python3 uar/portd/drive.py bazel-bin/uar/portd/uar_portd 100000'
spike/rattle/vm.sh sh 'gcc -O2 -o /tmp/uar-drive uar/portd/drive.c && /tmp/uar-drive bazel-bin/uar/portd/uar_portd 100000'
spike/rattle/vm.sh sh 'bazel-bin/uar/portext/uar_portext_rust tcp 100000'
```

- `drive.py` は、実行ファイルを子プロセスとして起動し、応答と終了コードを確かめてから、往復の時間を測る。ほかの形の実行ファイルにもそのまま使える。
- `//uar/porthost:uar_porthost_rust` と `//uar/portext:uar_portext_rust` は、Rust の `main` に Rattle のライブラリを結合した実行ファイルである。これだけをビルドしても証明は検査されない。ライブラリのターゲット(`//uar/porthost:uar_porthost`)を一緒にビルドする。
- `portnet/` は、依存を持つクレートを rules_rust の crate_universe で取り込む。版は `portnet/Cargo.lock` が固定する。最初のビルドは、取得を含めて約7分かかる。

  ```sh
  spike/rattle/vm.sh build //uar/portnet:all
  spike/rattle/vm.sh sh 'bash uar/portnet/certs.sh /tmp/uar-portnet-certs'
  spike/rattle/vm.sh sh 'bazel-bin/uar/portnet/drive bazel-bin/uar/portnet/uar_portnet /tmp/uar-portnet-certs 100000'
  ```

  `drive` は 127.0.0.1 で待ち、`uar_portnet` を子プロセスとして起動して、応答、終了コード、往復の時間を確かめる。`Cargo.toml` を変えたら、VM 上で `cargo generate-lockfile` を実行して `Cargo.lock` を作り直し、リポジトリに写す。
- `portext/` と `portnet/` は上流のワークスペースに無いクレートを使う。`vm.sh sync` が、`uar/*/NAME.MODULE.bazel` を上流の `MODULE.bazel` の末尾から `include` する行を足す。そのファイルが無くなれば、次の `sync` で行を外す。Bazel は上流の `MODULE.bazel.lock` も書き換える。上流のファイルを元に戻すには、VM で `git checkout MODULE.bazel MODULE.bazel.lock` を実行する。

`vm.sh` は `gcloud compute ssh` を使い、VM の利用者 `builder` としてコマンドを実行する。
