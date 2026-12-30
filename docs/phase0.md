# Phase 0 の結果

設計書 §14.1 の合否表の結果を、確認できた順に記録する。期限は3週間を上限の目安とする(開始: 2026-12-31)。

## 合否表

| # | 確認すること | 結果 | 根拠 |
| --- | --- | --- | --- |
| 1 | AnTT をビルドでき、小さな証明を検査できる | **合格** | 下記「項目1」 |
| 2 | Rattle をビルドでき、上流サンプルが検証を通る | 未着手 | VM が必要 |
| 3 | 有界 FIFO の関数的な契約を証明できる | 未着手 | Rattle が必要 |
| 4 | `&mut Ctx` 越しに Kernel の構造体不変条件を保てる | 未着手 | Rattle が必要 |
| 5 | 幽霊型引数付きの `Addr<M>` と注入 trait が書ける | 未着手 | Rattle が必要 |
| 6 | checked カウンタのオーバーフロー義務を解消できる | 未着手 | Rattle が必要 |
| 7 | AnTT 単体で、遷移関数、不変条件1つ、有界待ちを証明できる | 未着手 | GitHub Actions で実施できる |
| 8 | Rattle の契約から AnTT のモデル関数を参照できる | 未着手 | Rattle が必要 |
| 9 | AnTT のモデルを具体的な入力で評価できる | 未着手 | GitHub Actions で実施できる |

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

## 次に行う項目

項目7 と 9 は AnTT だけで進められる。Core Semantics の縮小版(ワーカー2つ、Mailbox、Round Robin)をモデルにして、不変条件1つと BW-1 を証明する。
