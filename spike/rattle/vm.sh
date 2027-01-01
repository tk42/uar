#!/bin/bash
# Phase 0 の Rattle スパイクを VM 上の上流ワークスペースへ写してビルドする。
#
#   vm.sh sync                 spike/rattle を VM の ~/src/rattle/rattle/uar へ写す。
#                              proofs/src (Phase 1 のモデル) も uar/model_lib/src へ写す。
#                              runtime/ (製品のクレート) を uar/runtime へ写し、proofs/src と
#                              refine/src をその uar/runtime/logic/{model,refine}/src へ写す
#   vm.sh build TARGET...      builder として bazel build を実行する
#   vm.sh sh 'COMMAND'         builder として上流ワークスペースで COMMAND を実行する
#
# VM、プロジェクト、ゾーンは環境変数で変えられる。
set -euo pipefail

vm=${UAR_VM:-rattle-build}
project=${UAR_PROJECT:-rattle-uar}
zone=${UAR_ZONE:-us-central1-a}
workspace='~/src/rattle/rattle'
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)

remote() {
  gcloud compute ssh "$vm" --project "$project" --zone "$zone" \
    --command "sudo -u builder -H bash -lc $(printf '%q' "cd $workspace && $1")"
}

case ${1:-} in
  sync)
    COPYFILE_DISABLE=1 tar czf - -C "$here" --exclude vm.sh --exclude README.md . | base64 |
      remote 'rm -rf uar && mkdir uar && base64 -d | tar xzf - -C uar'
    # Phase 1 のモデル (proofs/src) を、AnTT のライブラリ uar/model_lib の src として写す。
    # ルートの `mod Uar` は非公開で、ほかのライブラリから参照できない。写しの側で公開にする。
    COPYFILE_DISABLE=1 tar czf - -C "$root/proofs" src | base64 |
      remote 'base64 -d | tar xzf - -C uar/model_lib && sed -i "s/^mod Uar\$/pub mod Uar/" uar/model_lib/src/Lib.antt && grep -n "mod Uar" uar/model_lib/src/Lib.antt && find uar -type f | wc -l'
    # 製品のクレート (runtime/) を uar/runtime へ写す。モデル (proofs/src) と、モデルと実装の
    # 間の層 (refine/src) を、その AnTT のライブラリ uar/runtime/logic/{model,refine} の src にする。
    COPYFILE_DISABLE=1 tar czf - -C "$root" runtime proofs/src refine/src | base64 |
      remote 'base64 -d | tar xzf - -C uar && mv uar/proofs/src uar/runtime/logic/model/src && mv uar/refine/src uar/runtime/logic/refine/src && rmdir uar/proofs uar/refine && find uar/runtime -type f | wc -l'
    # uar/*/NAME.MODULE.bazel と uar/runtime/*/NAME.MODULE.bazel があれば、上流の MODULE.bazel の
    # 末尾から include する。無ければその行を外す。上流のワークスペースに無い依存を足すのに使う
    # (Phase 0 の項目10、docs/phase5a.md §11)。
    remote 'sed -i "/^include(\"\/\/uar\//d" MODULE.bazel; for file in uar/*/*.MODULE.bazel uar/runtime/*/*.MODULE.bazel; do [ -e "$file" ] && echo "include(\"//${file%/*}:${file##*/}\")" >> MODULE.bazel; done; grep -n "^include(\"//uar/" MODULE.bazel || true'
    ;;
  build)
    shift
    remote "bazel build $*"
    ;;
  sh)
    remote "$2"
    ;;
  *)
    sed -n '2,10p' "$0" >&2
    exit 2
    ;;
esac
