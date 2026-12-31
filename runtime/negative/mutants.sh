#!/bin/bash
# 製品のクレートの否定的な確認。
#
# 各ミュータントは、クレート1つを uar_mut/ へ写し、1か所を誤った内容に書き換えてビルドする。
# ビルドが拒否されれば、そのミュータントは「拒否」である。1つでも受理されれば、このスクリプトは
# 失敗する。spike/rattle/negative/mutants.sh と同じ方式である。
#
# VM 上の上流ワークスペース (~/src/rattle/rattle) で、builder として実行する。
# runtime/ は uar/runtime に写してある (spike/rattle/vm.sh sync)。
#
#   bash uar/runtime/negative/mutants.sh            すべて
#   bash uar/runtime/negative/mutants.sh NAME...    名前が一致するものだけ
set -uo pipefail

logs=${UAR_MUTANT_LOGS:-/tmp/uar-runtime-mutants}
mkdir -p "$logs"
wanted=("$@")
accepted=0
refused=0

# mutant NAME DIR FILE SED-EXPRESSION...
mutant() {
  local name=$1 dir=$2 file=$3
  shift 3
  if [ ${#wanted[@]} -gt 0 ]; then
    local found=0 it
    for it in "${wanted[@]}"; do [ "$it" = "$name" ] && found=1; done
    [ $found = 1 ] || return 0
  fi
  rm -rf uar_mut
  mkdir -p uar_mut
  cp -r "uar/runtime/$dir" "uar_mut/$dir"
  local args=() expression
  for expression; do args+=(-e "$expression"); done
  sed -i -E "${args[@]}" "uar_mut/$dir/$file"
  if cmp -s "uar/runtime/$dir/$file" "uar_mut/$dir/$file"; then
    echo "ERROR    $name: the edit changed nothing"
    accepted=$((accepted + 1))
    return 0
  fi
  if bazel build "//uar_mut/$dir:all" > "$logs/$name.log" 2>&1; then
    echo "ACCEPTED $name"
    accepted=$((accepted + 1))
  else
    refused=$((refused + 1))
    local why goals
    why=$(grep -m1 -E '^error' "$logs/$name.log" | cut -c1-160)
    goals=$(grep -oE '^ +goal [^ ,]+' "$logs/$name.log" | awk '{print $2}' | sort -u | tr '\n' ' ')
    echo "refused  $name: ${why:-no line that starts with error}${goals:+ [goals: ${goals% }]}"
  fi
}

# deliver (Core Semantics §4.2)。契約は refine/ の c_deliver。
mutant deliver-ignores-runtime kernel src/lib.rt 's/^        if d\.rid\(\) != cfg\.rid \{$/        if false {/'
mutant deliver-while-stopping kernel src/lib.rt 's/^            Phase::Stopping\(_\) => return SendResult::Stopped\(m\),$/            Phase::Stopping(_) => {}/'
mutant deliver-ignores-generation kernel src/lib.rt 's/^            Dest::Pid\(_, _, wanted\) => wanted == g,$/            Dest::Pid(_, _, wanted) => true,/'
mutant deliver-capacity-one-more kernel src/lib.rt 's/^        if !\(len < cap\) \{$/        if !(len <= cap) {/'
mutant deliver-keeps-running kernel src/lib.rt '/^            self\.phase = Phase::Stopping\(StopReason::CounterExhausted\);$/d'
mutant deliver-next-number kernel src/lib.rt 's/mailbox\.push\(\(seq, m\)\)/mailbox.push((seq + 1, m))/'
mutant deliver-next-place kernel src/lib.rt 's/^        match self\.workers\.get_mut\(w\) \{$/        match self.workers.get_mut(w + 1) {/'
mutant deliver-keeps-number kernel src/lib.rt 's/^        self\.seq = seq \+ 1;$/        self.seq = seq;/'
mutant deliver-wakes-created kernel src/lib.rt 's/^        if let Stage::Ready\(_\) = stage \{$/        if let Stage::Created = stage {/'
mutant deliver-queues-twice kernel src/lib.rt 's/^            if !self\.queue\.contains\(&w\) \{$/            if true {/'
mutant deliver-addr-is-gone kernel src/lib.rt 's/^        Dest::Addr\(_, _\) => SendResult::NotRunning\(m\),$/        Dest::Addr(_, _) => SendResult::Gone(m),/'
mutant deliver-no-bound kernel src/lib.rt '/^        requires \{ self\.old\.seq ≤ cfg\.now\.seq_max \}$/d'
# 契約から見た値(model)を誤る。
mutant model-stopped-is-full kernel src/lib.rt 's/ghost Stopped = \{ λ m\. specs\.send_stopped m \};/ghost Stopped = { λ m. specs.full m };/'
mutant model-worker-swaps kernel src/lib.rt 's/ghost Pid = \{ λ r w g\. specs\.c_pid r w g \};/ghost Pid = { λ r w g. specs.c_pid r g w };/'
# 定義の式の補題を規則から外す。
mutant rules-without-membership kernel proofs/Lib.antt 's/, has-true, has-false$//'

rm -rf uar_mut
echo "refused $refused, accepted $accepted"
[ "$accepted" = 0 ]
