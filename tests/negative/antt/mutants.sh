#!/usr/bin/env bash
# Mutation tests for proofs/src/Spike.antt.
#
# Each mutant breaks the model or weakens a hypothesis so that a proof in the
# file no longer holds. AnTT must refuse every mutant (exit status 1), and
# must accept the unchanged copy (exit status 0). A mutant that is accepted
# means the proofs do not depend on what they claim to be about.
#
# usage: mutants.sh ANTT PROOFS_DIR
#   ANTT        path of the antt binary
#   PROOFS_DIR  the proofs directory; the copy is made beside it, because the
#               project file mounts the standard library by a relative path
set -u

antt=$(realpath "$1")
proofs=$(realpath "$2")
work="$(dirname "$proofs")/.proofs-mutant"
file=src/Spike.antt
failed=0

trap 'rm -rf "$work"' EXIT

# name | sed expression
mutants=(
  "wrong-evaluation|s/ran wa 3, idle \]/ran wa 3, ran wb 2 ]/"
  "always-requeue|s/queue = enq (has_any (rest_of (f w))) w rest;/queue = enq true w rest;/"
  "never-requeue|s/queue = enq (has_any (rest_of (f w))) w rest;/queue = enq false w rest;/"
  "never-wake|s/queue = enq (is_nil (s.mail w)) w s.queue;/queue = enq false w s.queue;/"
  "keep-message|s/mail = put f w (rest_of (f w)) }/mail = f }/"
  "one-tick-short|s/→ ticks ins ≡ length pre\$/→ suc (ticks ins) ≡ length pre/"
)

check() {
  local status=0
  (cd "$work" && "$antt" check src) > "$work/check.log" 2>&1 || status=$?
  echo "$status"
}

fresh() {
  rm -rf "$work"
  cp -R "$proofs" "$work"
}

fresh
status=$(check)
echo "control (unchanged copy): exit status $status"
if [ "$status" -ne 0 ]; then
  cat "$work/check.log"
  echo "FAIL: the unchanged copy was not accepted"
  exit 2
fi

for entry in "${mutants[@]}"; do
  name=${entry%%|*}
  expr=${entry#*|}
  fresh
  sed -i.orig -e "$expr" "$work/$file"
  if cmp -s "$work/$file" "$work/$file.orig"; then
    echo "FAIL: mutant $name changed nothing; update its pattern"
    failed=1
    continue
  fi
  rm "$work/$file.orig"
  status=$(check)
  first=$(grep -m1 -E '^src/Spike.antt:[0-9]+' "$work/check.log" | cut -c1-160)
  echo "mutant $name: exit status $status  ${first}"
  if [ "$status" -ne 1 ]; then
    cat "$work/check.log"
    echo "FAIL: mutant $name was not refused"
    failed=1
  fi
done

exit "$failed"
