#!/bin/bash
# Runs the stages of upstream's rattle/bootstrap.sh in parts, so that a compiler can be built on
# GitHub's runners, whose jobs stop after six hours. The stages and their steps are upstream's
# (rattle/bootstrap/steps.sh); only the schedule is ours.
#
#   rattle-bootstrap.sh UPSTREAM SECONDS
#
# UPSTREAM is the rattle/ folder of the upstream checkout. The run works for at most SECONDS and
# then stops. It writes `done` or `more` to standard output on its last line. A later run with the
# same build/ folder goes on from where this one stopped:
#
# - each stage that ended leaves a mark in build/ci/;
# - stage 1 is resumable on its own: its work folder keeps each step that ended, and a step that was
#   stopped is made again;
# - the other stages are made whole. One that does not fit in the time left is left for the next run.
#
# At the end the compiler is build/rattle, as with ./bootstrap.sh.
set -euo pipefail

upstream=$(realpath "$1")
budget=$2
deadline=$((SECONDS + budget))
self=$(realpath "$0")

# The longest that each whole stage may take on a runner (4 vCPU), in seconds: about twice what it
# took on 2027-01-01 (stage 0 13 minutes, stage 2 44, stage 3 9, stage 4 5, stage 5 4; stage 1 took
# 3 hours 16 minutes). A stage starts only if this much time is left. Stage 1 is not listed: it may
# stop at any step.
declare -A need=([0]=1800 [2]=5400 [3]=1200 [4]=900 [5]=600)

# stage N: one stage of bootstrap.sh. It runs in a process of its own, under a time limit.
stage() {
  cd "$upstream"
  source bootstrap/steps.sh
  export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
  case $1 in
    0)
      build_antt
      generate_sources
      bootstrap/mounts/generate.sh
      ;;
    1)
      compile_with_antt build/stage1/bootstrap
      ;;
    2)
      compile_with_prover build/stage1/bootstrap build/stage2
      build_image
      link build/stage1/bootstrap build/stage2 rattle --image "$image"
      ;;
    3)
      optimize build/stage2/rattle build/stage3
      link build/stage2/rattle build/stage3 rattle --image "$image"
      ;;
    4 | 5)
      optimize build/stage$(($1 - 1))/rattle build/stage"$1" -O3 --profile compiler/cli/rattle/profile.txt
      link build/stage$(($1 - 1))/rattle build/stage"$1" rattle --image "$image"
      ;;
  esac
}

if [ "${3:-}" = --stage ]; then
  stage "$4"
  exit
fi

cd "$upstream"
marks=build/ci
if [ ! -d $marks ]; then
  rm -rf build/stage{1..5} build/rattle
  mkdir -p build/stage{1..5} $marks
fi

for n in 0 1 2 3 4 5; do
  [ ! -e $marks/stage$n ] || continue
  left=$((deadline - SECONDS))
  if [ "$n" != 1 ] && [ "$left" -lt "${need[$n]}" ]; then
    echo "Stage $n needs up to ${need[$n]}s and ${left}s are left; it is left for the next run" >&2
    echo more
    exit 0
  fi
  # A whole stage that was stopped starts again from nothing.
  if [ "$n" -ge 2 ]; then
    rm -rf "build/stage$n"
    mkdir -p "build/stage$n"
  fi
  echo "Stage $n (at ${SECONDS}s, ${left}s left)" >&2
  status=0
  timeout --signal=TERM --kill-after=120 "$left" "$self" "$upstream" 0 --stage "$n" >&2 || status=$?
  if [ "$status" = 124 ] || [ "$status" = 137 ]; then
    echo "Stage $n was stopped at the time limit" >&2
    echo more
    exit 0
  fi
  [ "$status" = 0 ] || exit "$status"
  touch "$marks/stage$n"
  echo "Stage $n ended at ${SECONDS}s" >&2
done

diff --recursive --brief build/stage4 build/stage5
install build/stage5/rattle build/rattle
echo "Stages 4 and 5 are equal. The compiler is build/rattle, and no theorem covers it." >&2
sha256sum build/rattle >&2
echo done
