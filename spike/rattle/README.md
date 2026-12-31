# Phase 0 の Rattle スパイク

設計書 §14.1 の項目3、4、5、6、8 を確かめるための小さな Rattle のクレート。結果は [docs/phase0.md](../../docs/phase0.md) にある。製品のコードではない。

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

`vm.sh` は `gcloud compute ssh` を使い、VM の利用者 `builder` としてコマンドを実行する。
