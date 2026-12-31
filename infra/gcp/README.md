# Rattle のビルド用 VM

Rattle コンパイラのビルドと、Rattle を使う作業(設計書 §14.1 の項目2〜6、8、Phase 2 以降)に使う Google Cloud の VM。環境の方針と記録した値は [docs/assumptions.md](../../docs/assumptions.md) にある。

VM は動いている間だけ課金される(ディスクは停止中も課金される)。使わないときは止めておく。

## 作成

```sh
gcloud compute instances create rattle-build \
  --project rattle-uar --zone us-central1-a \
  --machine-type e2-custom-12-49152 \
  --image-family ubuntu-2404-lts-amd64 --image-project ubuntu-os-cloud \
  --boot-disk-size 60GB \
  --max-run-duration 10h --instance-termination-action STOP \
  --no-service-account --no-scopes \
  --labels purpose=rattle-build \
  --metadata-from-file startup-script=infra/gcp/rattle-vm-startup.sh
```

- 12 vCPU、48 GiB。上流の目安(12コア、32 GiB で4〜6時間)に合わせた。
- `--max-run-duration 10h` は、ビルドが止まらなくなったときの保険。10時間で VM を停止する。
- サービスアカウントは付けない。VM から Google Cloud の API を呼ぶ必要がない。

## 最初の起動で行うこと

[rattle-vm-startup.sh](rattle-vm-startup.sh) が、最初の起動で次を一度だけ行い、成否によらず VM の電源を切る。

1. 環境(カーネル、CPU、AVX2、メモリ、イメージ)を記録する。
2. パッケージと Bazelisk を入れる。
3. 利用者 `builder` として、固定したコミットの上流を取得し、`rattle/bootstrap.sh` でコンパイラをブートストラップする。
4. 上流のサンプルを証明つきでビルドして実行する(`echo hello | bazel run //tests/programs/cat`)。項目2の確認にあたる。

2回目以降の起動では何もしない(`/var/lib/uar/started` がある)。

## 経過と結果の読み方

出力は VM の `/var/log/uar-bootstrap.log` とシリアルコンソールに出る。

```sh
gcloud compute instances get-serial-port-output rattle-build \
  --project rattle-uar --zone us-central1-a | grep 'uar:'
```

結果は `uar: status: ok` か `uar: status: failed: <段階>` の行で、VM では `/var/lib/uar/status` に残る。

VM が止まると、シリアルコンソールの出力は読めなくなる。止まった後で結果を読むには、起動スクリプトを [rattle-vm-report.sh](rattle-vm-report.sh) に替えて起動する(いまの起動スクリプトは下記の `rattle-vm-session.sh` なので、読み終えたら戻す)。このスクリプトは `/var/lib/uar/status` とログの末尾をシリアルコンソールに出し、10分後に電源を切る。ディスクの内容は変えない。

```sh
gcloud compute instances add-metadata rattle-build \
  --project rattle-uar --zone us-central1-a \
  --metadata-from-file startup-script=infra/gcp/rattle-vm-report.sh
gcloud compute instances start rattle-build --project rattle-uar --zone us-central1-a
gcloud compute instances get-serial-port-output rattle-build \
  --project rattle-uar --zone us-central1-a | grep 'uar-report:'
gcloud compute instances stop rattle-build --project rattle-uar --zone us-central1-a
```

## ビルドの後

2026-12-31 のブートストラップは成功した(`docs/phase0.md` の項目2)。その後、マシンタイプを `e2-standard-2`(2 vCPU、8 GiB)に下げ、起動スクリプトを [rattle-vm-session.sh](rattle-vm-session.sh) に替えた。

```sh
gcloud compute instances set-machine-type rattle-build \
  --project rattle-uar --zone us-central1-a --machine-type e2-standard-2
gcloud compute instances add-metadata rattle-build \
  --project rattle-uar --zone us-central1-a \
  --metadata-from-file startup-script=infra/gcp/rattle-vm-session.sh
```

マシンタイプの変更は、VM が止まっている間だけできる。

## 作業のしかた

VM を起動し、SSH でコマンドを送る。ツールチェーンは利用者 `builder` のものなので、`builder` として実行する。

```sh
gcloud compute instances start rattle-build --project rattle-uar --zone us-central1-a
gcloud compute ssh rattle-build --project rattle-uar --zone us-central1-a \
  --command "sudo -u builder -H bash -lc 'cd ~/src/rattle/rattle && bazel version'"
gcloud compute instances stop rattle-build --project rattle-uar --zone us-central1-a
```

- **4時間の上限。** `rattle-vm-session.sh` は、起動のたびに `shutdown -h +240` を予約する。止め忘れても、起動から4時間で電源が切れる。作業の途中で切れたら、もう一度起動する。上限は起動のたびに数え直される。
- **SSH の鍵。** `gcloud compute ssh` は、手元の `~/.ssh/google_compute_engine` の公開鍵をプロジェクトのメタデータに登録する。VM には外部 IP があり、SSH はその経路で届く。
- **場所。** 上流のチェックアウトは `/home/builder/src/rattle`、Bazel のワークスペースは `/home/builder/src/rattle/rattle`、Bazel は `/usr/local/bin/bazel`、ブートストラップしたコンパイラは `rattle/build/rattle` にある。
- **スパイクのビルド。** Phase 0 のスパイクは [spike/rattle](../../spike/rattle/README.md) の `vm.sh` で写してビルドする。
- **メモリ。** 8 GiB で、スパイクのクレートと、Bazel による AnTT 本体のビルド(項目8 で初回だけ走る)が通った。後者では `rustc` が一時 5 GiB を使った。

## 停止と起動

```sh
gcloud compute instances stop  rattle-build --project rattle-uar --zone us-central1-a
gcloud compute instances start rattle-build --project rattle-uar --zone us-central1-a
gcloud compute instances describe rattle-build --project rattle-uar --zone us-central1-a \
  --format 'value(status,machineType.basename())'
```
