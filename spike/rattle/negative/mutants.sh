#!/bin/bash
# Phase 0 の Rattle スパイクの否定的な確認。
#
# 各ミュータントは、スパイクのクレート1つを uar_mut/ へ写し、1か所を誤った内容に
# 書き換えてビルドする。ビルドが拒否されれば、そのミュータントは「拒否」である。
# 1つでも受理されれば、このスクリプトは失敗する。
#
# VM 上の上流ワークスペース (~/src/rattle/rattle) で、builder として実行する。
#
#   bash uar/negative/mutants.sh            すべて
#   bash uar/negative/mutants.sh NAME...    名前が一致するものだけ
set -uo pipefail

logs=${UAR_MUTANT_LOGS:-/tmp/uar-mutants}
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
  cp -r "uar/$dir" "uar_mut/$dir"
  local args=() expression
  for expression; do args+=(-e "$expression"); done
  sed -i -E "${args[@]}" "uar_mut/$dir/$file"
  if cmp -s "uar/$dir/$file" "uar_mut/$dir/$file"; then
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
    if [[ $why == *"as printed"* ]]; then
      why="error: $(grep -m1 -oE 'computed as far as they go.*' "$logs/$name.log" | cut -c1-160)"
    fi
    goals=$(grep -oE '^ +goal [^ ,]+' "$logs/$name.log" | awk '{print $2}' | sort -u | tr '\n' ' ')
    echo "refused  $name: ${why:-no line that starts with error}${goals:+ [goals: ${goals% }]}"
  fi
}

# 項目6: カウンタ。
mutant counter-adds-two counter src/lib.rt 's/self\.next = taken \+ 1;/self.next = taken + 2;/'
mutant counter-wrong-test counter src/lib.rt 's/if self\.next == u64::MAX/if self.next == 0/'
mutant counter-no-advance counter src/lib.rt 's/self\.next = after;/let _ = after;/'
mutant counter-weak-spec counter specs/Lib.antt 's/\(new ≡ old \+ 1\) × \(old \+ 1 < limit\)/(new ≡ old)/'

# 項目3: 有界 FIFO。
mutant fifo-over-capacity fifo src/lib.rt 's/self\.items\.len\(\) < self\.cap/self.items.len() <= self.cap/'
mutant fifo-invariant-only fifo src/lib.rt 's/self\.items\.len\(\) < self\.cap/self.items.len() <= self.cap/' '/ensures \{ \(result, self\.new\) ≡ specs\.push/d'
mutant fifo-push-front fifo src/lib.rt 's/push_back\(value\)/push_front(value)/'
mutant fifo-pop-newest fifo src/lib.rt 's/self\.items\.pop_front\(\)/self.items.pop_back()/'
mutant fifo-full-is-ok fifo specs/Lib.antt 's/\(Err value, queue\)/(Ok tt, queue)/'

mutant fifo-is-full-wrong fifo src/lib.rt 's/self\.items\.len\(\) >= self\.cap/self.items.len() > self.cap/'

# 項目4: Kernel と &mut Ctx。
mutant kernel-no-frame kernel src/lib.rt 's/^        ensures kept \{ ctx\.new\.1 ≡ ctx\.old\.1 \}$//'
mutant kernel-step-loops kernel src/lib.rt 's/^        self\.seen = event;$/        self.seen = event; while self.seen == event {}/'
mutant kernel-partial-step kernel src/lib.rt 's/^    fn step\(&mut self, event: u64, ctx: &mut Ctx\) \{$/    #[partial]\n    fn step(\&mut self, event: u64, ctx: \&mut Ctx) {/'
mutant kernel-actor-swaps-ctx kernel src/lib.rt 's/^        self\.seen = event;$/        self.seen = event; *ctx = Ctx::new(0);/'
mutant kernel-weak-invariant kernel src/lib.rt 's/ghost agrees: \{ ctx\.1 ≡ cap \}/ghost agrees: { cap ≤ ctx.1 }/'
mutant kernel-wrong-model kernel src/lib.rt 's/ghost next = \{ λ me event ctx\. \(event, \(specs\.push ctx event\)\.1\) \}/ghost next = { λ me event ctx. (event, ctx) }/'
mutant kernel-wrong-answer kernel src/lib.rt 's/ensures \{ result ≡ 2 \}/ensures { result ≡ 3 }/'

mutant demo-wrong-status demo src/main.rt 's/ensures \{ result ≡ 2 \}/ensures { result ≡ 3 }/'

# 項目4 の変形: Ctx<'a> が &mut を持つ。
mutant borrowed-no-capacity-frame borrowed src/lib.rt '/^        ensures kept \{ ctx\.new\.outbox\.old\.1 ≡ ctx\.old\.outbox\.old\.1 \}$/d'
mutant borrowed-no-reference-frame borrowed src/lib.rt 's/^        ensures same \{ ctx\.new\.outbox\.new ≡ ctx\.old\.outbox\.new \};$/        ;/'

# 項目5: Addr<M> と注入 trait。
mutant addr-wrong-child addr src/lib.rt 's/const CHILD: u32 = 1;/const CHILD: u32 = 0;/'
mutant addr-forged addr src/lib.rt 's/child: M::CHILD, of: PhantomData/child: 5, of: PhantomData/'
mutant addr-untyped addr src/lib.rt '/ghost typed: \{ child ≡ M-Message\.CHILD \}/d'
mutant addr-raw-misroute addr src/lib.rt 's/router\.send\(&clock, Tick \{ at: 2 \}\)/router.send_raw(0, Wire::ToClock(Tick { at: 2 }))/'
mutant addr-wrong-type addr src/lib.rt 's/router\.send\(&clock, Tick \{ at: 2 \}\)/router.send(\&greeter, Tick { at: 2 })/'
mutant addr-wrong-branch addr src/lib.rt 's/if self\.queue\.is_full\(\) \{/if !self.queue.is_full() {/'
mutant addr-full-is-ok addr src/lib.rt 's/→ \(result ≡ Err message\) × \(self\.new ≡ self\.old\)/→ (result ≡ Ok tt) × (self.new ≡ self.old)/'
mutant addr-no-precondition addr src/lib.rt '/requires \{ specs\.accepts child wire ≡ true \}/d'

# 項目8: モデル関数の参照。
mutant model-wrong-element model src/lib.rt 's/Some\(items\[0\]\)/Some(items[items.len() - 1])/'
mutant model-wrong-order model src/lib.rt 's/^    a < b$/    a <= b/'
mutant model-other-function model specs/Lib.antt 's/model_ltb a b = model\.ltb \(to_unary a\) \(to_unary b\)/model_ltb a b = model.eqb (to_unary a) (to_unary b)/'

rm -rf uar_mut
echo "refused $refused, accepted $accepted"
[ "$accepted" = 0 ]
