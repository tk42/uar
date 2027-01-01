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

# edit DIR FILE SED-EXPRESSION...
# 写しの FILE を書き換える。写しが無いか、何も変わらなければ失敗する。
edit() {
  local dir=$1 file=$2
  shift 2
  local args=() expression
  for expression; do args+=(-e "$expression"); done
  [ -f "uar_mut/$dir/$file" ] || return 1
  sed -i -E "${args[@]}" "uar_mut/$dir/$file"
  ! cmp -s "uar/runtime/$dir/$file" "uar_mut/$dir/$file"
}

# build NAME DIR
build() {
  local name=$1 dir=$2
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

# selected NAME: 名前が指定されていないか、指定された名前の1つである。
selected() {
  [ ${#wanted[@]} -eq 0 ] && return 0
  local it
  for it in "${wanted[@]}"; do [ "$it" = "$1" ] && return 0; done
  return 1
}

# copy DIR。DIR は入れ子でもよい(samples/jobs)。
copy() {
  rm -rf uar_mut
  mkdir -p "uar_mut/$(dirname "$1")"
  cp -r "uar/runtime/$1" "uar_mut/$1"
}

# mutant NAME DIR FILE SED-EXPRESSION...
mutant() {
  local name=$1 dir=$2 file=$3
  shift 3
  selected "$name" || return 0
  copy "$dir"
  if ! edit "$dir" "$file" "$@"; then
    echo "ERROR    $name: the edit changed nothing"
    accepted=$((accepted + 1))
    return 0
  fi
  build "$name" "$dir"
}

# mutant_two NAME DIR FILE SED-EXPRESSION FILE2 SED-EXPRESSION2
# 2つのファイルを1つずつ書き換える(実装を誤らせ、証明の側にもそれに合わせたものを足す)。
mutant_two() {
  local name=$1 dir=$2
  selected "$name" || return 0
  copy "$dir"
  if ! edit "$dir" "$3" "$4" || ! edit "$dir" "$5" "$6"; then
    echo "ERROR    $name: an edit changed nothing"
    accepted=$((accepted + 1))
    return 0
  fi
  build "$name" "$dir"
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
# 段階はコピーせず、その場で読む(wake と enqueue は deliver と notify が使う)。
mutant deliver-wakes-created kernel src/lib.rt '/^fn wake</,/^\}$/ s/^    if let Stage::Ready\(_\) = stage \{$/    if let Stage::Created = stage {/'
mutant deliver-queues-twice kernel src/lib.rt '/^fn enqueue\(/,/^\}$/ s/^    if !queue\.contains\(&w\) \{$/    if true {/'
mutant deliver-addr-is-gone kernel src/lib.rt 's/^        Dest::Addr\(_, _\) => SendResult::NotRunning\(m\),$/        Dest::Addr(_, _) => SendResult::Gone(m),/'
mutant deliver-no-bound kernel src/lib.rt '/^        requires \{ self\.old\.seq ≤ cfg\.now\.seq_max \}$/d'
# 契約から見た値(model)を誤る。
mutant model-stopped-is-full kernel src/lib.rt 's/ghost Stopped = \{ λ m\. specs\.send_stopped m \};/ghost Stopped = { λ m. specs.full m };/'
mutant model-worker-swaps kernel src/lib.rt 's/ghost Pid = \{ λ r w g\. specs\.c_pid r w g \};/ghost Pid = { λ r w g. specs.c_pid r g w };/'
# 定義の式の補題を規則から外す。
mutant rules-without-membership kernel proofs/Lib.antt 's/, has-true, has-false,$/,/'


# endGeneration (Core Semantics §4.3)。契約は refine/ の c_end_generation、c_end_if_live、c_remove。
mutant end-keeps-queue kernel src/lib.rt '/^        self\.st\.queue = kept;$/d'
mutant end-keeps-life kernel src/lib.rt '/^            worker\.life = Life::NoGen;$/d'
mutant end-says-generation-zero kernel src/lib.rt 's/^        self\.log\.push\(Obs::Exited\(w, g, r\)\);$/        self.log.push(Obs::Exited(w, 0, r));/'
mutant remove-keeps-all kernel src/lib.rt 's/^        if x != w \{$/        if true {/'
mutant remove-without-invariant kernel proofs/Invariants.antt 's/c_remove now\.w \(take now\.index now\.queue\.now\)/c_remove now.w now.queue.now/'
mutant end-if-dead kernel src/lib.rt 's/^                Life::NoGen => false,$/                Life::NoGen => true,/'
mutant rules-without-remove kernel proofs/Lib.antt 's/remove-nil, remove-take, /remove-nil, /'

# halt (Core Semantics §4.7)。契約は refine/ の c_halt、c_end_down、c_stop。
mutant halt-ends-first-only kernel src/lib.rt 's/^        self\.end_if_live\(k - 1, r\);$/        self.end_if_live(0, r);/'
mutant halt-for-normal kernel src/lib.rt 's/^        self\.end_down\(n, Reason::Shutdown\);$/        self.end_down(n, Reason::Normal);/'
mutant stop-keeps-sups kernel src/lib.rt '/^        self\.st\.sups = downs\(n\);$/d'
mutant stop-keeps-queue kernel src/lib.rt '/^        self\.st\.queue = Vec::new\(\);$/d'
mutant stop-says-nothing kernel src/lib.rt '/^        self\.log\.push\(Obs::RuntimeStopped\(r\)\);$/d'
mutant downs-are-up kernel src/lib.rt 's/made\.push\(Sup \{ up: false,/made.push(Sup { up: true,/'

# ホスト操作 (Core Semantics §3.3)。契約は refine/ の c_advance、c_inject、c_drain、c_shutdown。
mutant advance-one-short kernel src/lib.rt 's/^        if room < dt \{$/        if room <= dt {/'
mutant advance-keeps-clock kernel src/lib.rt '/^        c\.now = c\.now \+ dt;$/d'
mutant advance-stopped-is-ok kernel src/lib.rt 's/^        Phase::Stopped\(r\) => HostOut::AdvStopped\(r\),$/        Phase::Stopped(_) => HostOut::AdvOk,/'
mutant inject-does-not-halt kernel src/lib.rt '/^        a\.halt_if_stopping\(\);$/d'
mutant inject-no-bound kernel src/lib.rt '/^        requires \{ self\.seq ≤ cfg\.now\.seq_max \}$/d'
mutant drain-hands-nothing kernel src/lib.rt 's/out: HostOut::Drained\(outbox\)/out: HostOut::Drained(Vec::new())/'
mutant shutdown-other-reason kernel src/lib.rt 's/^        a\.halt\(StopReason::HostShutdown\);$/        a.halt(StopReason::CounterExhausted);/'
mutant shutdown-twice kernel src/lib.rt 's/^        Phase::Stopped\(r\) => HostOut::ShutDown\(r\),$/        Phase::Stopped(_) => HostOut::Invalid,/'

# notify (Core Semantics §4.4)。契約は refine/ の c_notify、c_notify_one、c_notify_slot。
mutant notify-keeps-number kernel src/lib.rt 's/^        self\.st\.seq = seq \+ 1;$/        self.st.seq = seq;/'
mutant notify-does-not-wake kernel src/lib.rt '/^        self\.st\.wake_worker\(v\);$/d'
mutant notify-keeps-old-entry kernel src/lib.rt '/^                self\.st\.put_slot\(v, x, Slot::Pending\(s, g, r\)\);$/d'
mutant notify-reads-target kernel src/lib.rt 's/match sh\.watches\.get\(v\)/match sh.watches.get(x)/'
mutant notify-twice kernel src/lib.rt 's/^        self\.notify_up\(cfg, sh, k - 1, x, g, r\);$/        self.notify_up(cfg, sh, k - 1, x, g, r); self.notify_one(cfg, sh, k - 1, x, g, r);/'

# startWorker と startSubtree (Core Semantics §4.5)。契約は refine/ の c_start_worker、c_start_subtree。
mutant start-keeps-generation kernel src/lib.rt '/^            worker\.generation = next;$/d'
mutant start-ignores-bound kernel src/lib.rt 's/^        if g == sh\.gen_max \{$/        if false {/'
mutant start-not-queued kernel src/lib.rt '/^        enqueue\(x, &mut self\.st\.queue\);$/d'
mutant start-no-bound kernel src/lib.rt '/pub fn start_worker/,/^    \{$/{/^        requires \{/d}'
mutant subtree-keeps-sups-down kernel src/lib.rt '/^        raise\(sh, s, &mut self\.st\.sups\);$/d'
mutant subtree-says-nothing kernel src/lib.rt '/^        self\.log\.push\(Obs::SupRestarted\(s\)\);$/d'
mutant raise-leaves-down kernel src/lib.rt 's/^            last\.up = true;$/            last.up = false;/'
mutant covers-ignores-ancestors kernel src/lib.rt 's/^        Some\(above\) => above\.contains\(&s\),$/        Some(above) => false,/'
mutant subtree-every-worker kernel src/lib.rt '/fn start_below/,/^    \}$/ s/^        if below\(sh, s, k - 1\) \{$/        if true {/'

# 方針と decide (Core Semantics §4.6)。契約は refine/ の c_decide、c_decision、c_do_restart。
mutant recent-counts-all kernel src/lib.rt 's/^        if age < win \{$/        if true {/'
mutant policy-budget-one-more kernel src/lib.rt 's/^    if kept\.len\(\) < budget \{$/    if kept.len() <= budget {/'
mutant decision-worker-as-sup kernel src/lib.rt 's/Node::AWorker\(w\) => match sh\.worker_modes\.get\(w\) \{/Node::AWorker(w) => match sh.sup_modes.get(w) {/'
mutant decide-says-nothing kernel src/lib.rt '/^        self\.log\.push\(Obs::Decided\(s, c, d\)\);$/d'
mutant restart-forgets kernel src/lib.rt '/^            kept\.push\(time\);$/d'

# escalate (Core Semantics §4.6)。契約は refine/ の c_climb、c_kill_subtree、c_kill_with。
mutant kill-keeps-sups kernel src/lib.rt '/^        lower\(sh, s, &mut self\.st\.sups\);$/d'
mutant kill-does-not-notify kernel src/lib.rt '/^        self\.notify_all\(cfg, sh, k, 0\);$/d'
mutant kill-dead-too kernel src/lib.rt 's/^            if self\.is_live\(k - 1\) \{$/            if true {/'
mutant climb-root-keeps-running kernel src/lib.rt '/^                self\.halt\(StopReason::RootRestartLimit\);$/d'
mutant climb-other-reason kernel src/lib.rt 's/Node::ASup\(s\), Reason::RestartLimit\);/Node::ASup(s), Reason::Shutdown);/'

# terminate (Core Semantics §4.7)。契約は refine/ の c_terminate。
mutant terminate-does-not-notify kernel src/lib.rt '/^        self\.notify\(cfg, sh, w, g, r\);$/d'
mutant terminate-own-place kernel src/lib.rt 's/^        self\.decide\(cfg, sh, p, Node::AWorker\(w\), r\);$/        self.decide(cfg, sh, w, Node::AWorker(w), r);/'
mutant terminate-no-bound kernel src/lib.rt '/pub fn terminate/,/^    \{$/{/requires seq/d}'

# 契約から見た値、不変条件、規則。
mutant model-restarted-swaps kernel src/lib.rt 's/ghost Restarted = \{ λ w g\. specs\.c_restarted w g \};/ghost Restarted = { λ w g. specs.c_restarted g w };/'
mutant recent-without-invariant kernel proofs/Invariants.antt 's/c_recent now\.time now\.win \(take now\.index now\.history\.now\)/c_recent now.time now.win now.history.now/'
mutant rules-without-bounded-next kernel proofs/Lib.antt '/^pub ruleset/,$ s/ bounded-next,//'

# TickBegin (Core Semantics §5.1)。契約は refine/ の c_tick_begin。
mutant begin-while-stopped kernel src/lib.rt '/pub fn tick_begin/,/^    \}$/ s/^        if let Phase::Stopped\(_\) = self\.phase \{$/        if false {/'
mutant begin-second-in-queue kernel src/lib.rt 's/let first = match self\.queue\.get\(0\) \{/let first = match self.queue.get(1) {/'
mutant begin-init-as-running kernel src/lib.rt 's/^                        \*stage = Stage::Initializing;$/                        *stage = Stage::Running;/'
mutant begin-ties-to-message kernel src/lib.rt 's/if s < least \{ Begin::Msg\(s\) \}/if s <= least { Begin::Msg(s) }/'
mutant begin-keeps-slot kernel src/lib.rt '/^                                \*slot = Slot::Empty;$/d'
# メッセージは型 M なので、番号として書くと型の検査で拒否される。
mutant begin-message-kind kernel src/lib.rt 's/Obs::StepBegan\(w, g, Kind::OfMsg\(s\)\)/Obs::StepBegan(w, g, Kind::OfMsg(m))/'

# CtxSend と CtxEmit (Core Semantics §5.2)。契約は refine/ の c_ctx_send、c_ctx_emit。
mutant send-outside-step kernel src/lib.rt '/pub fn ctx_send/,/^    \}$/ s/^        if !self\.in_step\(\) \{$/        if false {/'
mutant send-says-done kernel src/lib.rt 's/out: Internal::SendResult\(sent\)/out: Internal::Done/'
mutant send-no-bound kernel src/lib.rt '/pub fn ctx_send/,/^    \{$/{/requires seq/d}'
mutant emit-outside-step kernel src/lib.rt '/pub fn ctx_emit/,/^    \}$/ s/^        if !self\.in_step\(\) \{$/        if false {/'
mutant emit-one-more kernel src/lib.rt 's/if !\(self\.outbox\.len\(\) < sh\.k_out\) \{/if !(self.outbox.len() <= sh.k_out) {/'
mutant emit-not-kept kernel src/lib.rt '/^        c\.outbox\.push\(o\);$/d'

# TickEnd (Core Semantics §5.3)。契約は refine/ の c_tick_end。
mutant end-keeps-running kernel src/lib.rt '/^        c\.running = None;$/d'
mutant end-init-as-step kernel src/lib.rt 's/^            Stage::Initializing => is_init\(r\),$/            Stage::Initializing => is_step(r),/'
mutant end-next-not-queued kernel src/lib.rt 's/^            StepResult::Next\(st\) => self\.settle\(sh, w, st, true\),$/            StepResult::Next(st) => self.settle(sh, w, st, false),/'
mutant end-stop-as-shutdown kernel src/lib.rt 's/StepResult::StopSelf => self\.terminate\(cfg, sh, w, Reason::Normal\),/StepResult::StopSelf => self.terminate(cfg, sh, w, Reason::Shutdown),/'
mutant end-outcome-next kernel src/lib.rt 's/^        StepResult::StopSelf => Ended::Stop,$/        StepResult::StopSelf => Ended::Next,/'
mutant end-no-bound kernel src/lib.rt '/pub fn tick_end/,/^    \{$/{/requires bounded/d}'

# tick の入力の振り分け。契約は refine/ の c_step。
mutant step-skips-begin kernel src/lib.rt 's/^            Input::TickBegin => self\.tick_begin\(sh\),$/            Input::TickBegin => sidle(Internal::NoStep, self),/'

# 契約から見た値、再帰の大きさ、規則。
mutant model-began-swaps kernel src/lib.rt 's/ghost StepBegan = \{ λ w g k\. specs\.c_step_began w g k \};/ghost StepBegan = { λ w g k. specs.c_step_began g w k };/'
mutant rules-without-first-is kernel proofs/Lib.antt '/^pub ruleset/,$ s/ first-is,//'

# ホストから見た tick (Core Semantics §3.3)。契約は refine/ の c_tick、c_reply、c_run、c_body、c_apply。
mutant apply-drops-obs kernel src/lib.rt '/fn apply\(self/,/^    \}$/{/^        log\.append\(&mut obs\);$/d}'
mutant body-skips-end kernel src/lib.rt 's/^            None => return self\.apply\(cfg, sh, Input::TickEnd\(r\)\),$/            None => return self,/'
mutant body-skips-call kernel src/lib.rt 's/^        let a = self\.apply\(cfg, sh, call_input\(c\)\);$/        let a = self;/'
# 送信のメッセージ(型 M)を出力(型 O)にすると、型の検査で拒否される。
mutant call-send-as-emit kernel src/lib.rt 's/^        Call::Send\(d, m\) => Input::CtxSend\(d, m\),$/        Call::Send(_, m) => Input::CtxEmit(m),/'
mutant reply-init-generation-zero kernel src/lib.rt 's/let r = init_result\(act\.on_init\(w, g\)\);/let r = init_result(act.on_init(w, 0));/'
# 状態は型 S なので、0 を渡すと型の検査で拒否される。
mutant reply-step-state-zero kernel src/lib.rt 's/act\.on_step\(w, st, e\);/act.on_step(w, 0, e);/'
mutant init-err-as-fail kernel src/lib.rt 's/^        InitAnswer::Err\(c\) => StepResult::InitErr\(c\),$/        InitAnswer::Err(c) => StepResult::Fail(c),/'
mutant step-stop-as-fail kernel src/lib.rt 's/^        StepAnswer::Stop => StepResult::StopSelf,$/        StepAnswer::Stop => StepResult::Fail(0),/'
mutant begins-not-step kernel src/lib.rt 's/^        Internal::StartStep\(_, _, _\) => true,$/        Internal::StartStep(_, _, _) => false,/'
mutant tick-stopped-is-progress kernel src/lib.rt 's/^        Phase::Stopped\(r\) => HostOut::TickStopped\(r\),$/        Phase::Stopped(_) => HostOut::TickProgress,/'
mutant tick-idle-is-progress kernel src/lib.rt 's/if ran \{ HostOut::TickProgress \} else \{ HostOut::TickIdle \}/HostOut::TickProgress/'
mutant tick-drops-begin-obs kernel src/lib.rt 's/^        let a = Acc \{ st: state, log: obs \};$/        let a = Acc { st: state, log: Vec::new() };/'
mutant tick-no-bound kernel src/lib.rt '/pub fn tick</,/^    \{$/{/requires bounded/d}'
mutant apply-no-bound kernel src/lib.rt '/fn apply\(self/,/^    \{$/{/requires seq/d}'

# 操作の列 (Core Semantics §3.3)。契約は refine/ の c_operate、c_perform、c_play、c_answers。
mutant operate-drain-shuts-down kernel src/lib.rt 's/^            Op::Drain => self\.drain\(\),$/            Op::Drain => self.shutdown(),/'
mutant operate-inject-first-place kernel src/lib.rt 's/^            Op::Inject\(r, w, m\) => self\.inject\(cfg, r, w, m\),$/            Op::Inject(r, _, m) => self.inject(cfg, r, 0, m),/'
mutant perform-drops-obs kernel src/lib.rt '/pub fn perform</,/^    \}$/{/^        log\.append\(&mut obs\);$/d}'
mutant play-forgets-answer kernel src/lib.rt '/^        outs\.push\(out\);$/d'
mutant play-skips-op kernel src/lib.rt 's/^        let op = ops\.remove\(0\);$/        let op = ops.remove(0);\n        if 0 < ops.len() {\n            let _skipped = ops.remove(0);\n        }/'
mutant play-from-second kernel src/lib.rt 's/^        let a = self\.play_from\(cfg, sh, act, ops, &mut outs\);$/        let mut ops = ops;\n        if 0 < ops.len() {\n            let _first = ops.remove(0);\n        }\n        let a = self.play_from(cfg, sh, act, ops, \&mut outs);/'

# アクター、契約から見た値、規則。
mutant actor-step-unspecified kernel src/lib.rt '/^        ensures \{ result ≡ \(actors self\.now\)\.on_step w st e \};$/d' 's/^    fn on_step\(&self, w: usize, st: S, e: Event<M>\) -> \(Vec<Call<M, O>>, StepAnswer<S>\)$/    fn on_step(\&self, w: usize, st: S, e: Event<M>) -> (Vec<Call<M, O>>, StepAnswer<S>);/'
mutant actor-breaks-member kernel src/lib.rt 's/^        InitAnswer::Ok\(0\)$/        InitAnswer::Ok(1)/'
mutant model-inject-swaps kernel src/lib.rt 's/ghost Inject = \{ λ r w m\. specs\.do_inject r w m \};/ghost Inject = { λ r w m. specs.do_inject w r m };/'
mutant rules-without-perform-after kernel proofs/Lib.antt '/^pub ruleset/,$ s/ perform-after,//'
mutant rules-without-gens-set kernel proofs/Lib.antt '/^pub ruleset/,$ s/ gens-set,//'

# 上限が保たれること (tick と操作の列が、次の入力と次の操作の `requires` に使う)。
mutant deliver-forgets-gens kernel src/lib.rt '/pub fn deliver/,/^    \{$/{/ensures gens/d}'
mutant terminate-forgets-seq kernel src/lib.rt '/pub fn terminate/,/^    \{$/{/ensures seq/d}'
mutant start-forgets-seq kernel src/lib.rt '/pub fn start_worker/,/^    \{$/{/ensures seq/d}'
mutant begin-forgets-gens kernel src/lib.rt '/pub fn tick_begin/,/^    \{$/{/ensures gens/d}'
mutant step-forgets-bounded kernel src/lib.rt '/pub fn step\(/,/^    \{$/{/ensures bounded/d}'

# ジェネリックな Kernel: メッセージと状態を、コピーせずに動かすところ。型の検査は通り、契約の
# 証明で拒否される。
# 受理しなかった送信で、別のメッセージ(Mailbox の先頭)を返し、渡されたものを代わりに置く。
mutant deliver-full-returns-other kernel src/lib.rt 's/^            return SendResult::Full\(m\);$/            let mut m = m;\n            if let Some(worker) = self.workers.get_mut(w) {\n                if let Life::Live(_, mailbox, _) = \&mut worker.life {\n                    if let Some(e) = mailbox.get_mut(0) {\n                        m = replace(\&mut e.1, m);\n                    }\n                }\n            }\n            return SendResult::Full(m);/'
# 満杯のとき、メッセージを捨てて受理したと答える(M: Drop なので、捨てること自体は型が許す)。
mutant deliver-full-drops kernel src/lib.rt 's/^            return SendResult::Full\(m\);$/            return SendResult::Accepted;/'
# Mailbox の先頭ではなく、最後のメッセージを取る。
mutant begin-takes-last-message kernel src/lib.rt 's/^                            let \(_, m\) = mailbox\.remove\(0\);$/                            let last = mailbox.len() - 1;\n                            let (_, m) = mailbox.remove(last);/'
# 状態を取り出した後の段階を Running でなく Created にする。
mutant begin-leaves-created kernel src/lib.rt 's/^                            let old = replace\(stage, Stage::Running\);$/                            let old = replace(stage, Stage::Created);/'
# 呼び出しの列を後ろから行う。
mutant body-takes-last kernel src/lib.rt 's/^        let c = calls\.remove\(0\);$/        let last = calls.len() - 1;\n        let c = calls.remove(last);/'
# 操作の列を後ろから行う。
mutant play-takes-last kernel src/lib.rt 's/^        let op = ops\.remove\(0\);$/        let last = ops.len() - 1;\n        let op = ops.remove(last);/'
# 新しいメッセージを Mailbox の先頭に入れる。
mutant deliver-pushes-front kernel src/lib.rt 's/mailbox\.push\(\(seq, m\)\)/mailbox.insert(0, (seq, m))/'

# 最初の状態。契約は refine/ の c_start と、操作の `requires` が成り立つこと。
mutant first-seq-one kernel src/lib.rt 's/^            seq: 0,$/            seq: 1,/'
mutant first-queue-empty kernel src/lib.rt 's/^            queue: new_queue\(n\),$/            queue: Vec::new(),/'
mutant first-queue-reversed kernel src/lib.rt 's/^        queue\.push\(count\);$/        queue.push(n - 1 - count);/'
mutant first-sups-down kernel src/lib.rt 's/made\.push\(Sup \{ up: true,/made.push(Sup { up: false,/'
mutant first-sups-per-worker kernel src/lib.rt 's/^            sups: new_sups\(m\),$/            sups: new_sups(n),/'
mutant first-generation-one kernel src/lib.rt 's/made\.push\(Worker \{ generation: 0,/made.push(Worker { generation: 1,/'
mutant first-no-slots kernel src/lib.rt 's/empties\(n\)\) \}\);/empties(0)) });/'
mutant first-forgets-value kernel src/lib.rt '/pub fn start\(/,/^    \{$/{/ensures \{ result ≡ specs\.c_start n m \}/d}'
# 値の契約が無いとき、操作の列の `requires` は上限の契約から出る。
mutant first-only-seq kernel src/lib.rt '/pub fn start\(/,/^    \{$/{/ensures \{ result ≡ specs\.c_start n m \}/d;/ensures bounded/d}'
mutant first-only-bounded kernel src/lib.rt '/pub fn start\(/,/^    \{$/{/ensures \{ result ≡ specs\.c_start n m \}/d;/ensures seq/d}'
mutant rules-without-zeros-le kernel proofs/Lib.antt '/^pub ruleset/,$ s/ gens-replicate, zeros-le/ gens-replicate/'

# 停止しない step を持つアクター (設計書 §12.1 の T-12)。クレートは `#![total]` なので、アクターの
# メソッドの本体に終わらないループや再帰があれば、その本体で拒否される。`#[partial]` で外すと、
# 本体は受理されるが、そのアクターを Kernel に渡す total な関数 (play_quiet) で拒否される。
mutant actor-step-loops kernel src/lib.rt 's/^        \(Vec::new\(\), StepAnswer::Next\(st\)\)$/        while st == st {}\n        (Vec::new(), StepAnswer::Next(st))/'
# ループの不変条件と測度を与えても、測度が減ることを示せない。
mutant_two actor-step-loops-measured kernel src/lib.rt 's/^        \(Vec::new\(\), StepAnswer::Next\(st\)\)$/        while st == st {}\n        (Vec::new(), StepAnswer::Next(st))/' proofs/Invariants.antt '$ a abbrev pub impl-Actors-u64-u64-u64-for-Quiet-on_step {𝓁} : given.impl-Actors-u64-u64-u64-for-Quiet-on_step-given {𝓁, _}\nimpl-Actors-u64-u64-u64-for-Quiet-on_step = record { loop-st = λ now. now.st ≡ now.st; loop-st-measure = λ now. now.st; }'
mutant actor-step-recurses kernel src/lib.rt 's/^        \(Vec::new\(\), StepAnswer::Next\(st\)\)$/        if st != 0 {\n            return self.on_step(_w, st, _e);\n        }\n        (Vec::new(), StepAnswer::Next(st))/'
mutant actor-step-partial kernel src/lib.rt 's/^    fn on_step\(&self, _w: usize, st: u64, _e: Event<u64>\) -> \(Vec<Call<u64, u64>>, StepAnswer<u64>\) \{$/    #[partial]\n    fn on_step(\&self, _w: usize, st: u64, _e: Event<u64>) -> (Vec<Call<u64, u64>>, StepAnswer<u64>) {/'
mutant actor-partial-step-loops kernel src/lib.rt 's/^    fn on_step\(&self, _w: usize, st: u64, _e: Event<u64>\) -> \(Vec<Call<u64, u64>>, StepAnswer<u64>\) \{$/    #[partial]\n    fn on_step(\&self, _w: usize, st: u64, _e: Event<u64>) -> (Vec<Call<u64, u64>>, StepAnswer<u64>) {/' 's/^        \(Vec::new\(\), StepAnswer::Next\(st\)\)$/        while st == st {}\n        (Vec::new(), StepAnswer::Next(st))/'
mutant actor-init-partial kernel src/lib.rt 's/^    fn on_init\(&self, _w: usize, _g: u64\) -> InitAnswer<u64> \{$/    #[partial]\n    fn on_init(\&self, _w: usize, _g: u64) -> InitAnswer<u64> {/'

# アダプタのための問い合わせ(Kernel の側)。契約は refine/ の a_current と is_none。
mutant query-gen-of-ended kernel src/lib.rt '/pub fn current_gen\(&self, w: usize\) -> Option<u64>$/,/^    \}$/ s/^                Life::NoGen => None,$/                Life::NoGen => Some(worker.generation),/'
mutant query-between-inverted kernel src/lib.rt '/pub fn between_steps\(&self\) -> bool$/,/^    \}$/ s/^            None => true,$/            None => false,/'

# ホストアダプタ (runtime/adapter、docs/phase4.md §4)。契約は refine/ の Adapter.antt。
# refine/ のアダプタのミュータント (tests/negative/antt/refine.mutants) と同じ誤りを、Rattle の側に入れる。
mutant adapter-deadline-early adapter src/lib.rt 's/^        if self\.acc\.time\(\) < d\.due \{$/        if self.acc.time() < 0 {/'
mutant adapter-deadline-of-ended-fires adapter src/lib.rt 's/^        if !self\.live\(d\.worker, d\.generation\) \{$/        if false {/'
mutant adapter-reply-to-new-generation adapter src/lib.rt 's/^        if !self\.live\(r\.worker, r\.generation\) \{$/        if false {/'
mutant adapter-operation-not-logged adapter src/lib.rt '/^    fn run</,/^    \}$/ { /^        log\.push\(seen\);$/d }'
mutant adapter-latest-keeps-old adapter src/lib.rt 's/^            Policy::Latest => false,$/            Policy::Latest => true,/'
mutant adapter-hold-loses-input adapter src/lib.rt '/^    fn hold</,/^    \}$/ { /^            s\.dropped = s\.dropped \+ 1;$/d }'
# メッセージはコピーできないので、受理されなかったメッセージは答えから取り出して戻す。
# ステップの途中の inject は、Kernel を呼ばずにログに書く。
mutant adapter-idle-not-logged adapter src/lib.rt '/^    fn offer</,/^    \}$/ { /^        log\.push\(seen\);$/d }'
mutant adapter-idle-calls-kernel adapter src/lib.rt 's/^        if self\.acc\.between_steps\(\) \{$/        if true {/'
mutant adapter-deadline-lost adapter src/lib.rt 's/^                s\.deadlines\.push\(Deadline \{ worker: worker, generation: generation, due: due, msg: msg \}\);$/                let _ = (generation, due, msg);/'
mutant adapter-reply-lost adapter src/lib.rt 's/^                s\.waiting\.push\(Reply \{ worker: worker, generation: generation, msg: msg \}\);$/                let _ = (generation, msg);/'
mutant adapter-flush-loses-input adapter src/lib.rt 's/^                s\.held\.push\(Inbound \{ policy: policy, key: key, worker: worker, msg: msg \}\);$/                let _ = (policy, key, msg);/'
# 順序と回数。
mutant adapter-replies-new-first adapter src/lib.rt 's/^        all\.append\(&mut rs\);$/        rs.append(\&mut all);/' 's/^        s\.reply_each\(cfg, sh, act, rd, k, hold_max, all\)$/        s.reply_each(cfg, sh, act, rd, k, hold_max, rs)/'
mutant adapter-ticks-past-idle adapter src/lib.rt 's/^        if busy\(&out\) \{$/        if busy(\&out) || true {/'
mutant adapter-drains-before-ticks adapter src/lib.rt 's/^        let s = s\.ticks\(cfg, sh, act, rd, k, hold_max, k\);$/        let s = s.drain(cfg, sh, act, rd, k, hold_max);/' 's/^        s\.drain\(cfg, sh, act, rd, k, hold_max\)$/        s.ticks(cfg, sh, act, rd, k, hold_max, k)/'
mutant adapter-sent-reversed adapter src/lib.rt 's/^            Ask::Out\(o\) => s\.sent\.push\(o\),$/            Ask::Out(o) => s.sent.insert(0, o),/'
# 契約から見た値(model)、上限、規則。
mutant adapter-model-discard-is-keep adapter src/lib.rt 's/ghost Discard = \{ specs\.discard \};/ghost Discard = { specs.keep };/'
mutant adapter-model-log-forgets adapter src/lib.rt 's/acc = acc; log = specs\.seen_ops log;/acc = acc; log = [];/'
mutant adapter-hold-no-room adapter src/lib.rt '/^    fn hold</,/^    \{$/ { /^        requires room/d }'
mutant adapter-rules-without-inject-back adapter proofs/Lib.antt '/^pub ruleset/,$ s/ inject-back,//'
# 例のアクター `Clock` と `read`。実装が refine/ の clock と read に一致しないもの、停止しないもの (T-12)。
mutant adapter-clock-fail-code adapter src/lib.rt 's/^                    return \(calls, StepAnswer::Fail\(3\)\);$/                    return (calls, StepAnswer::Fail(4));/'
mutant adapter-read-due-late adapter src/lib.rt 's/Ask::At\(Deadline \{ worker: 0, generation: 0, due: o - 100, msg: 7 \}\)/Ask::At(Deadline { worker: 0, generation: 0, due: o - 99, msg: 7 })/'
mutant adapter-read-loops adapter src/lib.rt 's/^        if o < 100 \{$/        while o == o {}\n        if o < 100 {/'
mutant adapter-read-partial adapter src/lib.rt 's/^    fn read\(&self, o: u64\) -> Ask<u64, u64> \{$/    #[partial]\n    fn read(\&self, o: u64) -> Ask<u64, u64> {/'
mutant adapter-clock-partial-loops adapter src/lib.rt 's/^    fn on_step\(&self, _w: usize, st: u64, e: Event<u64>\) -> \(Vec<Call<u64, u64>>, StepAnswer<u64>\) \{$/    #[partial]\n    fn on_step(\&self, _w: usize, st: u64, e: Event<u64>) -> (Vec<Call<u64, u64>>, StepAnswer<u64>) {/' 's/^        \(calls, StepAnswer::Next\(st\)\)$/        while st == st {}\n        (calls, StepAnswer::Next(st))/'

# Kernel を宣言から作る関数。契約は refine/ の記録。
mutant kernel-config-new-swapped kernel src/lib.rt 's/Config \{ rid: rid, caps: caps, seq_max: seq_max, time_max: time_max \}/Config { rid: rid, caps: caps, seq_max: time_max, time_max: seq_max }/'

# 型付きファサード (runtime/facade、docs/phase4.md §5)。契約は refine/ の Facade.antt。
# アドレスを宣言の役割によらずに作る、別の位置に作る、宣言の範囲の外を読む。
mutant facade-addr-any-role facade src/lib.rt 's/^        if self\.has_role\(w, M::KIND\) \{$/        if true {/'
mutant facade-addr-wrong-place facade src/lib.rt 's/Some\(Addr \{ rid: self\.rid, place: w, of: PhantomData \}\)/Some(Addr { rid: self.rid, place: 0, of: PhantomData })/'
mutant facade-role-out-of-range facade src/lib.rt 's/^        if w < self\.roles\.len\(\) \{$/        if true {/'
# Pid を Addr にする、init に古い世代の Pid を渡す。
mutant facade-pid-is-addr facade src/lib.rt 's/^        Dest::Pid\(self\.rid, self\.place, self\.generation\)$/        Dest::Addr(self.rid, self.place)/'
mutant facade-pid-generation-zero facade src/lib.rt 's/generation: g, of: PhantomData/generation: 0, of: PhantomData/'
# 射影できないメッセージを別のコードで拒否する。
mutant facade-step-wrong-code facade src/lib.rt 's/None => \(Vec::new\(\), StepAnswer::Fail\(65535\)\),/None => (Vec::new(), StepAnswer::Fail(7)),/'
# 検査付きの送信が検査しない、宛先の位置を読み誤る。
mutant facade-checked-always-sends facade src/lib.rt 's/^    if t\.has_role\(dest_place\(d\), k\) \{$/    if true {/'
mutant facade-checked-wrong-place facade src/lib.rt 's/^        Dest::Addr\(_, w\) => w,$/        Dest::Addr(_, _w) => 0,/'

# 設計書 §12.2 のサンプル (runtime/samples/jobs、docs/phase4.md §5)。契約は refine/ の Jobs.antt。
# 役割の型の誤り: ワーカーの型を集計役の番号にする(別の子のアドレス)、誤った注入、誤った射影。
mutant jobs-kind-wrong samples/jobs src/lib.rt 's/^    const KIND: u64 = 2;$/    const KIND: u64 = 3;/'
mutant jobs-inject-wrong samples/jobs src/lib.rt 's/^        Msg::G\(self\)$/        Msg::G(AggMsg::Ack)/'
mutant jobs-project-wrong samples/jobs src/lib.rt 's/^            Msg::G\(m\) => Some\(m\),$/            Msg::G(_m) => Some(AggMsg::Ack),/'
# 木の誤り: ワーカーを再起動しない(temporary)、予算を増やす。
mutant jobs-worker-temporary samples/jobs src/lib.rt 's/worker_modes\.push\(Mode::Permanent\);/worker_modes.push(Mode::Temporary);/'
mutant jobs-budget-two samples/jobs src/lib.rt 's/^    max_restarts\.push\(1\);$/    max_restarts.push(2);/'
# ジョブを失う: Down で入れ直さない、失われたことを出力しない、ほかのワーカーのジョブを忘れる。
mutant jobs-no-resubmit samples/jobs src/lib.rt 's/^                Some\(a\) => send\(calls, &a, DispMsg::Submit\(p\.job, 1\)\),$/                Some(_a) => {}/'
mutant jobs-lost-not-told samples/jobs src/lib.rt 's/^            st\.backlog\.push\(Out::Lost\(p\.job\)\);$/            let _ = p.job;/'
mutant jobs-pending-forgotten samples/jobs src/lib.rt 's/^        st\.pending\.push\(p\);$/        let _ = p;/'
# Outbox: Ack の後に容量より多く出す。Pid を Ack のたびに知らせる。失敗するジョブを取り違える。
mutant jobs-credit-three samples/jobs src/lib.rt 's/^    st\.credit = 2;$/    st.credit = 3;/'
mutant jobs-hello-every-ack samples/jobs src/lib.rt 's/^    if st\.said \{$/    if false {/'
mutant jobs-poison-other samples/jobs src/lib.rt 's/^                    if j == 3 \{$/                    if j == 4 {/'
# 期待する出力の誤り: 失われたジョブを結果があったとする。
mutant jobs-sent-no-loss samples/jobs src/lib.rt 's/specs\.o_result 6 2, specs\.o_lost 3 \]/specs.o_result 6 2, specs.o_result 3 1 ]/'

# 殻のための取り出し (docs/phase5a.md §2)。取り出した列を返さない、別の列を取り出す、観測イベントを
# 空にしない。
mutant kernel-take-log-keeps kernel src/lib.rt 's/^        replace\(&mut self\.log, Vec::new\(\)\)$/        Vec::new()/'
mutant adapter-take-sent-keeps adapter src/lib.rt 's/^        replace\(&mut self\.sent, Vec::new\(\)\)$/        Vec::new()/'
mutant adapter-take-discarded-takes-waiting adapter src/lib.rt 's/^        replace\(&mut self\.discarded, Vec::new\(\)\)$/        replace(\&mut self.waiting, Vec::new())/'
mutant adapter-take-events-keeps adapter src/lib.rt 's/^        self\.acc\.take_log\(\)$/        Vec::new()/'

# 殻で駆動する例 (runtime/samples/timer、docs/phase5a.md §3)。時計が戻ったように見える読みを使う、
# 捨てた数の確かめを外す、ラウンドを行わずに行ったと答える、期限をすぐにする、効果の識別子の世代を
# 誤る、通し番号をあふれさせて 0 に戻す、効果の要求でないものを効果の実行へ渡す。
mutant timer-clock-goes-back samples/timer src/lib.rt 's/^        if self\.last < reading \{$/        if true {/'
mutant timer-round-no-room samples/timer src/lib.rt 's/^        if r\.inbound\.len\(\) > ROUND_MAX \|\| s\.dropped\(\) > 18446744073709551615 - 1024 \{$/        if r.inbound.len() > ROUND_MAX {/'
mutant timer-round-not-done samples/timer src/lib.rt 's/^        let s = s\.round\(&cfg, &sh, &app, &app, 256, 64, r\);$/        let _ = r;/'
mutant timer-deadline-now samples/timer src/lib.rt 's/Ask::At\(Deadline \{ worker: w, generation: g, due: d, msg: TMsg::Fired\(d\) \}\)/Ask::At(Deadline { worker: w, generation: g, due: 0, msg: TMsg::Fired(d) })/'
mutant timer-effect-generation-zero samples/timer src/lib.rt 's/calls\.push\(Call::Emit\(TOut::Effect\(w, st\.generation, st\.seq, n\)\)\);/calls.push(Call::Emit(TOut::Effect(w, 0, st.seq, n)));/'
mutant timer-seq-wraps samples/timer src/lib.rt 's/^    if s < 18446744073709551615 \{ s \+ 1 \} else \{ s \}$/    if s < 18446744073709551615 { s + 1 } else { 0 }/'
mutant timer-got-is-effect samples/timer src/lib.rt 's/^        TOut::Got\(_, _, _, _\) => false,$/        TOut::Got(_, _, _, _) => true,/'

# 落ちた後の復旧 (runtime/samples/timer、docs/phase5a.md §15)。結果が効果に答えたかの判定で、通し
# 番号を見ない、Unknown を答えとしない、世代を見ない。済んでいない効果の列から、答えられたものを
# 除かない。効果の要求でない出力も列に足す。高々1回の効果を渡し直す。Unknown を別の世代へ入れる。
# Once を効果の要求としない。AskOnce で通し番号を進めない。Unknown の出力の通し番号を誤る。時計の
# 起点を単位で掛けない。列の式の補題を規則から外す。
mutant timer-answers-any-seq samples/timer src/lib.rt 's/^        TMsg::Answer\(x, _\) => x == s,$/        TMsg::Answer(x, _) => true,/'
mutant timer-answers-not-unknown samples/timer src/lib.rt 's/^        TMsg::Unknown\(x\) => x == s,$/        TMsg::Unknown(x) => false,/'
mutant timer-answers-any-generation samples/timer src/lib.rt 's/^    if r\.worker != w \|\| r\.generation != g \{$/    if r.worker != w {/'
mutant timer-settle-keeps samples/timer src/lib.rt 's/^    if done \{$/    if false {/'
mutant timer-issue-all samples/timer src/lib.rt 's/^    if is_effect\(o\) \{$/    if true {/'
mutant timer-lost-retry-once samples/timer src/lib.rt 's/^        TOut::Once\(w, g, s, _\) => Lost::Tell\(.*$/        TOut::Once(_, _, _, _) => Lost::Retry,/'
mutant timer-lost-other-generation samples/timer src/lib.rt 's/Lost::Tell\(Reply \{ worker: \*w, generation: \*g,/Lost::Tell(Reply { worker: *w, generation: 0,/'
mutant timer-once-not-effect samples/timer src/lib.rt 's/^        TOut::Once\(_, _, _, _\) => true,$/        TOut::Once(_, _, _, _) => false,/'
mutant timer-once-seq-kept samples/timer src/lib.rt '/TMsg::AskOnce\(n\) => \{/,/^                \}$/ s/seq: bump\(st\.seq\)/seq: st.seq/'
mutant timer-unknown-wrong-seq samples/timer src/lib.rt 's/TOut::Unknown\(w, st\.generation, s\)/TOut::Unknown(w, st.generation, 0)/'
mutant timer-anchor-no-scale samples/timer src/lib.rt 's/if now < 18446744073709 \{ now \* UNIT_NS \}/if now < 18446744073709 { now }/'
mutant rules-without-settle-head samples/timer proofs/Lib.antt 's/take_of_length-le, with_actors-nil, settle-empty, settle-head$/take_of_length-le, with_actors-nil, settle-empty/'

# 殻 (runtime/shell) とポート形態 (runtime/port)。外部の関数の公理を受け入れる宣言を外す。
mutant shell-no-axioms shell BUILD.bazel '/^    axioms = \["uar_shell"\],$/d'
mutant port-no-axioms port BUILD.bazel '/^    axioms = \["uar_portform"\],$/d'
# ポート形態: tick の後に観測イベントを取り出さない(型の不変条件と契約)、passer が自分へ送る、
# T-11 をリンク形態で行うときに別のアクターを渡す、T-11 の呼び出し列の最初のメッセージを変える。
mutant port-events-kept port src/main.rt 's/^        let events = a\.take_log\(\);$/        let events = Vec::new();/'
mutant port-passer-to-itself port src/main.rt 's/^                let to = if w == 0 \{ 1 \} else \{ 0 \};$/                let to = w;/'
mutant port-link-other-actor port src/main.rt 's/play_from_start\(&cfg, &sh, &Passer \{\}, 2, 1, t11_ops\(\)\)/play_from_start(\&cfg, \&sh, \&Echo {}, 2, 1, t11_ops())/'
mutant port-t11-other-message port src/main.rt 's/^    ops\.push\(Op::Inject\(0, 0, 3\)\);$/    ops.push(Op::Inject(0, 0, 4));/'

# 設計書 §12.2.1 のサンプル (runtime/samples/sensors、docs/phase5a.md §12)。再接続の待ちを変える、
# 見張り役がしきい値を越えるたびに知らせる(越えた縁だけでなく)、しきい値と期限を変える、待って
# いない指示にも Done と Cancel を出す、指示の識別子の世代を誤る、期限を効果の実行へ渡す、読みを
# 最新だけにせず全部を残す、古い世代の開始の要求でも開き直す、根の予算を変える、筋書きの出力と
# 捨てた結果の値を誤る。
mutant sensors-backoff-wrong samples/sensors src/lib.rt 's/^        40$/        30/'
mutant sensors-alert-every-reading samples/sensors src/lib.rt 's/^    if st\.high \{$/    if false {/'
mutant sensors-threshold-wrong samples/sensors src/lib.rt 's/^pub const THRESHOLD: u64 = 100;$/pub const THRESHOLD: u64 = 101;/'
mutant sensors-timeout-wrong samples/sensors src/lib.rt 's/^pub const TIMEOUT: u64 = 200;$/pub const TIMEOUT: u64 = 199;/'
mutant sensors-answer-unpending samples/sensors src/lib.rt 's/^    if found \{$/    if true {/'
mutant sensors-effect-generation-zero samples/sensors src/lib.rt 's/calls\.push\(Call::Emit\(SOut::Command\(w, st\.generation, st\.seq, k, v\)\)\);/calls.push(Call::Emit(SOut::Command(w, 0, st.seq, k, v)));/'
mutant sensors-timer-is-effect samples/sensors src/lib.rt 's/^        SOut::Timer\(_, _, _, _\) => false,$/        SOut::Timer(_, _, _, _) => true,/'
mutant sensors-reading-keep samples/sensors src/lib.rt 's/Inbound \{ policy: Policy::Latest, key: k,/Inbound { policy: Policy::Keep, key: k,/'
mutant sensors-stale-start samples/sensors src/lib.rt 's/^            if g == st\.generation \{$/            if true {/'
mutant sensors-root-budget-one samples/sensors src/lib.rt 's/^    max_restarts\.push\(2\);$/    max_restarts.push(1);/'
mutant sensors-sent-no-cancel samples/sensors src/lib.rt 's/specs\.o_cancel 4 0 1,/specs.o_done 4 0 1 151,/'
mutant sensors-discarded-other-generation samples/sensors src/lib.rt 's/\[ specs\.s_reply 4 0 \(specs\.m_result 2 9\) \]/[ specs.s_reply 4 1 (specs.m_result 2 9) ]/'

# WebSocket と HTTP のサンプル (runtime/samples/feed、docs/phase5a.md §16)。後退の値を変える、揺らぎの
# 式を変える、戻しの境界を1つずらす、ping の答えが無くても失敗しない、開いた後にキー 1 を購読し直さ
# ない、最初の生存確認の期限を KEEP から外す、開く効果を復旧で渡し直す扱いにする、取り消しが待って
# いる指示を除かない、ping を効果として渡さない、接続の Supervisor の予算を変える。
mutant feed-backoff-wrong samples/feed src/lib.rt 's/^        400$/        300/'
mutant feed-jitter-other samples/feed src/lib.rt 's/\* 40503\) % 65536;/* 40502) % 65536;/'
mutant feed-reset-off-by-one samples/feed src/lib.rt 's/else if t - st\.upat < RESET \{/else if t - st.upat <= RESET {/'
mutant feed-keepalive-ignores-silence samples/feed src/lib.rt 's/if !st\.heard \{/if false {/'
mutant feed-resubscribe-skips-key samples/feed src/lib.rt 's/if bit\(1, st\.mask\) \{/if false {/'
mutant feed-first-beat-late samples/feed src/lib.rt 's/calls\.push\(Call::Emit\(FOut::Beat\(w, g, 0, later\(t, KEEP\)\)\)\);/calls.push(Call::Emit(FOut::Beat(w, g, 0, later(t, RESET))));/'
mutant feed-open-retried samples/feed src/lib.rt '/FOut::Open\(w, g\) => Lost::Tell/d'
mutant feed-cancel-keeps-pending samples/feed src/lib.rt 's/msg: FMsg::Unknown\(\*s\) \}, l\),/msg: FMsg::Timeout(*s) }, l),/'
mutant feed-ping-not-effect samples/feed src/lib.rt 's/FOut::Ping\(_, _, _\) => true,/FOut::Ping(_, _, _) => false,/'
mutant feed-link-budget samples/feed src/lib.rt 's/max_restarts\.push\(5\);/max_restarts.push(4);/'

# 接続を持つ殻 (runtime/netshell)。外部の関数の公理を受け入れる宣言を外す。
mutant netshell-no-axioms netshell BUILD.bazel '/^    axioms = \["uar_netshell"\],$/d'

rm -rf uar_mut
echo "refused $refused, accepted $accepted"
[ "$accepted" = 0 ]
