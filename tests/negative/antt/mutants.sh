#!/usr/bin/env bash
# Mutation tests for the models under proofs/src.
#
# Each mutant breaks the model or weakens a hypothesis so that a proof in the
# file no longer holds. AnTT must refuse every mutant (exit status 1), and
# must accept the unchanged copy (exit status 0). A mutant that is accepted
# means the proofs do not depend on what they claim to be about.
#
# A mutant may name a declaration. Then that declaration must be among the
# refused ones, so the mutant shows that this particular proof notices the
# change, not only that something in the project does.
#
# A mutant may name several files, separated by commas; the same change is
# made in each. Uar/Moves.antt restates the changes of the model, so a mutant
# of the model that is to reach a proof built on it changes both alike.
#
# usage: mutants.sh ANTT PROOFS_DIR [LIST]
#   ANTT        path of the antt binary
#   PROOFS_DIR  the proofs directory; the copy is made beside it, because the
#               project file mounts the standard library by a relative path
#   LIST        a file of mutants for another project (refine/), one on a
#               line in the form of the entries below; without it the
#               mutants are those of proofs/, listed in this file
set -u

antt=$(realpath "$1")
proofs=$(realpath "$2")
work="$(dirname "$proofs")/.proofs-mutant"
failed=0

trap 'rm -rf "$work"' EXIT

# name | file(s) | sed expression | declaration that must be refused (optional)
mutants=(
  # the Phase 0 spike
  "wrong-evaluation|src/Spike.antt|s/ran wa 3, idle \]/ran wa 3, ran wb 2 ]/"
  "always-requeue|src/Spike.antt|s/queue = enq (has_any (rest_of (f w))) w rest;/queue = enq true w rest;/"
  "never-requeue|src/Spike.antt|s/queue = enq (has_any (rest_of (f w))) w rest;/queue = enq false w rest;/"
  "never-wake|src/Spike.antt|s/queue = enq (is_nil (s.mail w)) w s.queue;/queue = enq false w s.queue;/"
  "keep-message|src/Spike.antt|s/mail = put f w (rest_of (f w)) }/mail = f }/"
  "one-tick-short|src/Spike.antt|s/→ ticks ins ≡ length pre\$/→ suc (ticks ins) ≡ length pre/"
  # the model: each changes what the scenario of Uar/Example.antt observes
  "down-before-message|src/Uar/Step.antt|s/(take_msg e.0 e.1) (take_slot t.0)/(take_slot t.0) (take_msg e.0 e.1)/"
  "no-restart-budget|src/Uar/Types.antt|s/r) restart escalate) stop/r) restart restart) stop/"
  "forget-attempt|src/Uar/Step.antt|s/(σ.sup s).history ++ \[ σ.now \]/(σ.sup s).history/"
  "new-number-on-overwrite|src/Uar/Step.antt|s/a = on_state (put_slot v x (pending s g r)) a/a = on_state (put_slot v x (pending a.st.seq g r)) a/"
  "stale-down-generation|src/Uar/Step.antt|s/out = start_step w st (down x g r);/out = start_step w st (down x (suc g) r);/"
  # the model: each changes what the runs of Uar/Nested.antt observe
  "restart-all-workers|src/Uar/Step.antt|s/start_below s xs (cond (below s x) (start_worker x a) a)/start_below s xs (start_worker x a)/|opening-log-is"
  "kill-all-workers|src/Uar/Step.antt|s/cond (below s x \&\& is_live (σ.worker x).life) (x ∷ live_below s σ xs)/cond (is_live (σ.worker x).life) (x ∷ live_below s σ xs)/|opening-log-is"
  "kill-in-declaration-order|src/Uar/Step.antt|s/let k = live_below s a.st (reverse S.workers) in/let k = live_below s a.st S.workers in/|rootfail-log-is"
  "restart-keeps-history|src/Uar/Step.antt|s/cond (covers s t) (record { up = false; history = \[\] }) (σ.sup t)/cond (covers s t) (record (σ.sup t) { up = false }) (σ.sup t)/|opening-mid-history"
  # I-12: each breaks drained ++ outbox = emitted
  "emit-without-record|src/Uar/Step.antt|s/outbox = σ.outbox ++ \[ o \]; emitted = σ.emitted ++ \[ o \] }/outbox = σ.outbox ++ [ o ] }/|ctx_emit-balanced"
  "drain-keeps-outbox|src/Uar/Step.antt|s/drained = σ.drained ++ σ.outbox; outbox = \[\] }/drained = σ.drained ++ σ.outbox }/|do_drain-balanced"
  "halt-clears-outbox|src/Uar/Step.antt|s/^              queue = \[\];\$/              queue = []; outbox = [];/|halt-kept"
  # S-11: each breaks that Drained returns what Drain adds to `drained`
  "drain-answers-nothing|src/Uar/Step.antt|s/out = drained_out σ.outbox;/out = drained_out [];/|do_drain-drawn"
  "drain-drops-earlier|src/Uar/Step.antt|s/drained = σ.drained ++ σ.outbox; outbox = \[\] }/drained = σ.outbox; outbox = [] }/|do_drain-drawn"
  "collected-in-reverse|src/Uar/Drained.antt|s/collected (o ∷ os) = handed S o ++ collected os/collected (o ∷ os) = collected os ++ handed S o/|play-drawn"
  # I-5 and I-7: each breaks what holds between steps or in a step
  "halt-keeps-queue|src/Uar/Step.antt|s/^              queue = \[\];\$/              queue = σ.queue;/|halt-calm"
  "inject-keeps-stopping|src/Uar/Step.antt|s/let a = halt_if_stopping p.0.phase (fresh p.0) in/let a = fresh p.0 in/|do_inject-inv"
  "begin-forgets-running|src/Uar/Step.antt|s/running = some w;/running = none;/|begin_life-inv"
  "settle-keeps-stage|src/Uar/Step.antt|s/record (put_life w (live (ready st) mb sl) σ) {/record (put_life w (live stg mb sl) σ) {/|settle_life-quiet"
  # I-6: each leaves a due worker out of the queue, or keeps one that is not due
  "end-keeps-queue|src/Uar/Step.antt|s/^ \{14\}queue = remove S.dec_worker w σ.queue\$/              queue = σ.queue/|end_generation-queued"
  "begin-keeps-queue|src/Uar/Step.antt|s/^ \{8\}queue = remove S.dec_worker w σ.queue\$/        queue = σ.queue/|begin_life-queued"
  "deliver-no-wake|src/Uar/Step.antt|s/queue = wake_stage stg w σ.queue/queue = σ.queue/|deliver_live-queued"
  "notify-no-wake|src/Uar/Step.antt|s/queue = wake_stage stg v σ.queue/queue = σ.queue/|notify_slot-queued"
  "settle-always-requeue|src/Uar/Step.antt|s/cond (act && has_pending mb (least_slot (S.watches w) sl))/cond act/|settle_life-queued"
  # TickBegin begins a step for a due worker: a pending Down that is never taken
  "down-never-taken|src/Uar/Step.antt|s/next_event \[\] (some t) = take_slot t.0/next_event [] (some t) = nothing/|begin_next-begins"
  # I-3 and I-4: a full mailbox takes one more; a mailbox loses nothing when a message is taken
  "no-full-check|src/Uar/Step.antt|s/cond (ltb (length mb) (S.cap w))/cond true/|deliver_live-each"
  "take-keeps-message|src/Uar/Step.antt|s/state = record (put_life w (live running (tail mb) sl) σ) {/state = record (put_life w (live running mb sl) σ) {/|begin_ready-each"
  # I-9: a supervisor that is down keeps something, or something starts under it
  "lower-keeps-history|src/Uar/Step.antt|s/cond (covers s t) (record { up = false; history = \[\] }) (σ.sup t)/cond (covers s t) (record (σ.sup t) { up = false }) (σ.sup t)/|lower-in-history"
  "halt-keeps-sups|src/Uar/Step.antt|/^              sup = λ t. record { up = false; history = \[\] };\$/d|halt-tidy"
  "escalate-records-below|src/Uar/Step.antt|s/choose d c (do_restart p (a_sup s) c) (climb p ps c))/choose d c (do_restart s (a_sup s) c) (climb p ps c))/|climb-tidy"
  "kill-spares-workers|src/Uar/Step.antt|s/(notify_all k (end_each k shutdown a))/(notify_all k a)/|kill_subtree-tidy"
  "raise-above|src/Uar/Step.antt|s/cond (covers s t) (record (σ.sup t) { up = true })/cond (covers t s) (record (σ.sup t) { up = true })/|raise-in"
  # I-8: a pending Down that does not carry the last exit of its target
  "end-forgets-reason|src/Uar/Step.antt|s/{ life = no_gen; last_reason = some r }) σ) {/{ life = no_gen }) σ) {/|ended-last"
  "notify-unwatched|src/Uar/Step.antt|s/^        (cond (pos (count S.dec_worker x (S.watches v)))\$/        (cond true/|notify_one-told"
  "restart-same-generation|src/Uar/Step.antt|s/^                    gen = suc (σ.worker x).gen;\$/                    gen = (σ.worker x).gen;/|start_worker-told"
  "overwrite-keeps-old-exit|src/Uar/Step.antt|s/a = on_state (put_slot v x (pending s g r)) a/a = on_state (put_slot v x (pending s g' r')) a/|notify_slot-told"
  # host operations: an input of an operation that is answered Invalid
  "tick-refused-after-stop|src/Uar/Step.antt|s/(cond (is_stopped σ.phase) (idle no_step σ) (begin_pick σ (pick σ.queue)))/(cond (is_stopped σ.phase) (idle invalid σ) (begin_pick σ (pick σ.queue)))/|tick_begin-begun"
  "no-end-while-stopping|src/Uar/Step.antt|s/allowed (stopping sr) stg r = fits_step stg r/allowed (stopping sr) stg r = false/|allowed-running"
  "emit-refused-when-full|src/Uar/Step.antt|s/(idle (emit_result (emit_full o)) σ))/(idle invalid σ))/|ctx_emit-mid"
  "shutdown-without-reason|src/Uar/Step.antt|s/shut_out (stopped r) = shut_down r/shut_out (stopped r) = host_invalid/|shut_out-valid"
  "init-ends-as-step|src/Uar/Host.antt|s/init_result (answer_ok st) = init_ok st/init_result (answer_ok st) = next st/|init_result-is"
  "end-before-calls|src/Uar/Host.antt|s/body (c ∷ cs) r = call_input c ∷ body cs r/body (c ∷ cs) r = of_step (tick_end_in r) ∷ call_input c ∷ body cs r/|body-taken"
  # host operations: what the host is told
  "stopped-tick-says-progress|src/Uar/Host.antt|s/tick_out ran (stopped r) = tick_stopped r/tick_out ran (stopped r) = cond ran tick_progress tick_idle/|scenario-answers-is"
  "idle-tick-says-progress|src/Uar/Host.antt|s/tick_out ran active = cond ran tick_progress tick_idle/tick_out ran active = tick_progress/|quiet-answers-is"
  # I-1 and I-11: a counter that counts past its limit, an outbox that takes one more
  "seq-past-limit|src/Uar/Step.antt,src/Uar/Moves.antt|s/eqb σ.seq S.seq_max/eqb σ.seq (suc S.seq_max)/;s/eqb a.st.seq S.seq_max/eqb a.st.seq (suc S.seq_max)/|bounds-moves"
  "gen-past-limit|src/Uar/Step.antt,src/Uar/Moves.antt|s/eqb (σ.worker x).gen S.gen_max/eqb (σ.worker x).gen (suc S.gen_max)/;s/eqb (a.st.worker x).gen S.gen_max/eqb (a.st.worker x).gen (suc S.gen_max)/|bounds-moves"
  "advance-ignores-now|src/Uar/Step.antt,src/Uar/Moves.antt|s/ltb (S.time_max - σ.now) dt/ltb S.time_max dt/|bounds-moves"
  "outbox-one-more|src/Uar/Step.antt,src/Uar/Moves.antt|s/ltb (length σ.outbox) S.k_out/ltb (length σ.outbox) (suc S.k_out)/|bounds-moves"
  # S-1: a restart that keeps the generation number
  "restart-keeps-number|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Later.antt,src/Uar/Bounds.antt|s/gen = suc (σ.worker x).gen;/gen = (σ.worker x).gen;/;s/gen = suc (a.st.worker x).gen;/gen = (a.st.worker x).gen;/|later-moves"
  # I-10: a restart at the full budget, a history that keeps the attempts outside the window
  "restart-at-budget|src/Uar/Types.antt|s/(cond (ltb (length (recent now win h)) r) restart escalate)/(cond (ltb (length (recent now win h)) (suc r)) restart escalate)/|policy-restart"
  "history-keeps-old|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Budget.antt,src/Uar/Subtree.antt|s/history = recent σ.now (S.window s) (σ.sup s).history ++ \[ σ.now \]/history = (σ.sup s).history ++ [ σ.now ]/|noted-budget"
  # I-2 and the order of I-3: a number that is given out and not counted, an
  # overwritten slot that takes the next number, a message that goes to the front
  "message-number-not-counted|src/Uar/Step.antt,src/Uar/Moves.antt|/mb ++ \[ (σ.seq, m) \]/,/seq = suc σ.seq;/s/seq = suc σ.seq;/seq = σ.seq;/|numbered-moves"
  "slot-number-not-counted|src/Uar/Step.antt,src/Uar/Moves.antt|/pending σ.seq g r/,/seq = suc σ.seq;/s/seq = suc σ.seq;/seq = σ.seq;/|numbered-moves"
  "overwrite-takes-number|src/Uar/Step.antt,src/Uar/Moves.antt|s/on_state (put_slot v x (pending s g r)) a/on_state (put_slot v x (pending a.st.seq g r)) a/;s/P (put_slot S v x (pending s g r) σ) lg/P (put_slot S v x (pending σ.seq g r) σ) lg/|numbered-moves"
  "message-to-front|src/Uar/Step.antt,src/Uar/Moves.antt|s/mb ++ \[ (σ.seq, m) \]/[ (σ.seq, m) ] ++ mb/|numbered-moves"
  # S-2 and S-3: the later of two events first, the slot with the greatest
  # number first, a step that is observed with another number than it took
  "later-event-first|src/Uar/Step.antt|s/next_event (e ∷ mb) (some t) = cond (ltb e.0 t.1)/next_event (e ∷ mb) (some t) = cond (ltb t.1 e.0)/|msg-taken"
  "greatest-slot-first|src/Uar/Step.antt|s/better x (pending s g r) (some t) = cond (ltb s t.1)/better x (pending s g r) (some t) = cond (ltb t.1 s)/|better-rest"
  "step-shows-another-number|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Began.antt|s/(of_msg s)/(of_msg (suc s))/|link-moves"
  # S-4: an exit that is observed with the number of the next generation
  "exit-shows-next-generation|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Began.antt|s/exited w (a.st.worker w).gen r/exited w (suc (a.st.worker w).gen) r/;s/exited w (σ.worker w).gen r/exited w (suc (σ.worker w).gen) r/|past-ended"
  # S-6: a Down that is observed with the number of the next generation, a
  # restart of a worker whose generation has not ended
  "down-shows-next-generation|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Began.antt,src/Uar/Exits.antt|s/(of_down s x g r)/(of_down s x (suc g) r)/|down-recent"
  "restart-without-exit|src/Uar/Step.antt|s/(notify w (a.st.worker w).gen r (end_generation w r a))/(notify w (a.st.worker w).gen r a)/|terminate-at"
  # S-9: the policy is asked about a generation that exited with Shutdown
  "decide-after-shutdown|src/Uar/Step.antt,src/Uar/Moves.antt|s/end_active w stop_self a = terminate w normal a/end_active w stop_self a = terminate w shutdown a/;s/terminate-at w normal pre a refl h/terminate-at w shutdown pre a refl h/|end_active-at"
  # S-7: a restarted worker is not Created
  "restart-not-created|src/Uar/Step.antt|s/life = live created \\[\\] (λ y. empty);/life = live initializing [] (λ y. empty);/|start_worker-fresh"
  # BW-1: a woken worker goes to the head of the queue, enqueue adds at the
  # head
  "wake-to-front|src/Uar/Step.antt|s/wake_stage (ready st) w q = enqueue S.dec_worker w q/wake_stage (ready st) w q = w ∷ q/|within-wake"
  "enqueue-to-front|src/Uar/Queue.antt|s/add_if zero w q = q ++ \\[ w \\]/add_if zero w q = w ∷ q/|within-add_if"
  # BW-2: a step of any worker counts as a step of `w`; init counts as a
  # step; the pending slots, or the mailbox, are left out of the count; the
  # row may have one step fewer
  "step-of-any-worker|src/Uar/Handing.antt|s/starts (start_step x st e) = agreed (S.dec_worker x w)/starts (start_step x st e) = true/|starts-slot"
  "init-counts-as-step|src/Uar/Handing.antt|s/starts (start_init x k) = false/starts (start_init x k) = agreed (S.dec_worker x w)/|starts-life"
  "rank-without-slots|src/Uar/Handing.antt|s/rank (live stg mb sl) = lows mb (slows sl S.workers)/rank (live stg mb sl) = lows mb zero/|kept-down"
  "rank-without-mailbox|src/Uar/Handing.antt|s/rank (live stg mb sl) = lows mb (slows sl S.workers)/rank (live stg mb sl) = slows sl S.workers/|kept-msg"
  "one-step-short|src/Uar/Handing.antt|s/→ ltb j (wsteps S w ops (play S front before (fresh S (init S)))) ≡ true/→ ltb j (suc (wsteps S w ops (play S front before (fresh S (init S))))) ≡ true/|bw2"
  # S-10: the first changes the model, the second what the theorem counts as SupExited
  "restart-same-number|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Renewed.antt|s/gen = suc (σ.worker x).gen;/gen = (σ.worker x).gen;/|rose-moves"
  "restarted-counts-as-exited|src/Uar/Renewed.antt|s/IsFall (sup_restarted t) s = ⊥/IsFall (sup_restarted t) s = t ≡ s/|rose-moves"
  # S-5: the first two change what notify is told (another generation than the
  # one that exited, another reason); the other two change what the theorems
  # claim (the exit is that of the next generation, a slot is emptied only by handing)
  "notify-other-generation|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Down.antt,src/Uar/Due.antt,src/Uar/Local.antt,src/Uar/Outputs.antt,src/Uar/Running.antt,src/Uar/Subtree.antt|s/ w (a.st.worker w).gen r (end_generation/ w (suc (a.st.worker w).gen) r (end_generation/g;s/ w (a.st.worker w).gen r pre (end_generation/ w (suc (a.st.worker w).gen) r pre (end_generation/g|terminate-at"
  "escalate-notifies-normal|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Down.antt,src/Uar/Due.antt,src/Uar/Local.antt,src/Uar/Outputs.antt,src/Uar/Running.antt,src/Uar/Subtree.antt|s/(a.st.worker x).gen shutdown/(a.st.worker x).gen normal/g|notify_all-at"
  "slot-holds-next-generation|src/Uar/Pending.antt|s/Among (exited x g r) (apply S pick inp (fresh S σ)).log/Among (exited x (suc g) r) (apply S pick inp (fresh S σ)).log/|pending-exited"
  "emptied-only-by-handing|src/Uar/Pending.antt|s/⊎ Left S (apply S pick inp (fresh S σ)).log v (σ.worker v).gen)/⊎ Handed S (apply S pick inp (fresh S σ)).log v (σ.worker v).gen x s)/|pending-fate"
  # S-8: the first two change the model (an attempt is not recorded; the
  # window of the policy is one shorter than W); the others change what the
  # theorems claim (the tally is kept across periods; one fewer than R in a
  # window; a period ends only when the runtime stops; the tally counts
  # nothing, which the evaluation of Uar/Example.antt notices; no Decided
  # after an Exited)
  "attempt-not-recorded|src/Uar/Step.antt,src/Uar/Moves.antt,src/Uar/Budget.antt,src/Uar/Subtree.antt,src/Uar/Window.antt|s/history = recent σ.now (S.window \\([st]\\)) (σ.sup \\([st]\\)).history ++ \\[ σ.now \\]/history = recent σ.now (S.window \\1) (σ.sup \\2).history/|marked-mine"
  "policy-window-shorter|src/Uar/Types.antt|s/recent now win (t ∷ h) = cond (ltb (now - t) win)/recent now win (t ∷ h) = cond (ltb (suc (now - t)) win)/|within-recent"
  "tally-across-periods|src/Uar/Window.antt|s/tick s n (sup_exited t) l = cond (covers S t s) \\[\\] l/tick s n (sup_exited t) l = l/|held-moves"
  "window-holds-fewer|src/Uar/Window.antt|s/(tally S s tr \\[\\]))) (suc (S.max_restarts s)) ≡ true/(tally S s tr []))) (S.max_restarts s) ≡ true/|window-budget"
  "period-ends-only-at-stop|src/Uar/Window.antt|s/ends s (sup_exited t) = covers S t s/ends s (sup_exited t) = false/|lowered-up"
  "tally-counts-nothing|src/Uar/Window.antt|s/tick s n (decided t c d) l = ite (S.dec_sup t s) (choose d l (l ++ \\[ n \\]) l) l/tick s n (decided t c d) l = l/|scenario-tally-is"
  "no-decision-after-exit|src/Uar/Window.antt|s/is_halt (exited w g r) = false/is_halt (exited w g r) = true/|closing-moves"
  # BW-3: each changes the bound, or what "has begun init" means
  "bw3-one-tick-short|src/Uar/Delivery.antt|s/+ k) (ticks S ops)\$/+ k) (suc (ticks S ops))/|delivers"
  "bw3-init-not-counted|src/Uar/Delivery.antt|s/(j + flag (is_new S (a.st.worker w).life)) + k)/(j + zero) + k)/|delivers"
  "bw3-turn-one-short|src/Uar/Delivery.antt|s/turns (suc r) = suc (turns r + q)/turns (suc r) = turns r + q/|turns-mul"
  "init-begun-still-new|src/Uar/Handing.antt|s/is_new (live initializing mb sl) = false/is_new (live initializing mb sl) = true/|seen-moves"
  # the queue lemmas
  "enqueue-twice|src/Uar/Queue.antt|s/add_if (suc k) w q = q\$/add_if (suc k) w q = q ++ [ w ]/"
)

if [ $# -ge 3 ]; then
  mapfile -t mutants < <(grep -v -e '^#' -e '^$' "$3")
fi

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
  IFS='|' read -r name files expr expect <<< "$entry"
  fresh
  unchanged=""
  IFS=',' read -r -a file_list <<< "$files"
  for file in "${file_list[@]}"; do
    sed -i.orig -e "$expr" "$work/$file"
    if cmp -s "$work/$file" "$work/$file.orig"; then
      unchanged="$unchanged $file"
    fi
    rm "$work/$file.orig"
  done
  if [ -n "$unchanged" ]; then
    echo "FAIL: mutant $name changed nothing in$unchanged; update its pattern"
    failed=1
    continue
  fi
  status=$(check)
  errors=$(grep -E '^src/[^ ]+\.antt:[0-9]+:[0-9]+: [A-Z]' "$work/check.log")
  if [ -n "$expect" ]; then
    shown=$(grep -m1 -F "in \`$expect\`" <<< "$errors" | cut -c1-150)
  else
    shown=$(head -n 1 <<< "$errors" | cut -c1-150)
  fi
  echo "mutant $name: exit status $status  ${shown}"
  if [ "$status" -ne 1 ]; then
    cat "$work/check.log"
    echo "FAIL: mutant $name was not refused"
    failed=1
  elif [ -n "$expect" ] && [ -z "$shown" ]; then
    cut -c1-200 <<< "$errors"
    echo "FAIL: mutant $name was refused, but not in $expect"
    failed=1
  fi
done

exit "$failed"
