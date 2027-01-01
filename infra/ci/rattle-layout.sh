#!/bin/bash
# Lays out UAR in the upstream Bazel workspace, as `spike/rattle/vm.sh sync` does on the VM, but
# with both folders on this machine. GitHub Actions uses it (.github/workflows/rattle.yml).
#
#   rattle-layout.sh UAR WORKSPACE
#
# UAR is this repository; WORKSPACE is upstream's rattle/ folder. The result is WORKSPACE/uar:
#
# - spike/rattle (without vm.sh and README.md) as uar/;
# - proofs/src as uar/model_lib/src, with its root `mod Uar` made public;
# - runtime/ as uar/runtime, with proofs/src as uar/runtime/logic/model/src and refine/src as
#   uar/runtime/logic/refine/src.
#
# The lines of WORKSPACE/MODULE.bazel that include //uar/ are made again from uar/*/NAME.MODULE.bazel
# and uar/runtime/*/NAME.MODULE.bazel.
# Keep this in step with the `sync` of spike/rattle/vm.sh.
set -euo pipefail

root=$(realpath "$1")
cd "$2"

rm -rf uar
mkdir uar
tar cf - -C "$root/spike/rattle" --exclude vm.sh --exclude README.md . | tar xf - -C uar
tar cf - -C "$root/proofs" src | tar xf - -C uar/model_lib
sed -i "s/^mod Uar\$/pub mod Uar/" uar/model_lib/src/Lib.antt
grep -n "mod Uar" uar/model_lib/src/Lib.antt
find uar -type f | wc -l

tar cf - -C "$root" runtime proofs/src refine/src | tar xf - -C uar
mv uar/proofs/src uar/runtime/logic/model/src
mv uar/refine/src uar/runtime/logic/refine/src
rmdir uar/proofs uar/refine
find uar/runtime -type f | wc -l

sed -i '/^include("\/\/uar\//d' MODULE.bazel
for file in uar/*/*.MODULE.bazel uar/runtime/*/*.MODULE.bazel; do
  if [ -e "$file" ]; then echo "include(\"//${file%/*}:${file##*/}\")" >> MODULE.bazel; fi
done
grep -n '^include("//uar/' MODULE.bazel || true
