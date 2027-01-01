# runtime

The Rattle code of UAR. Its contracts are stated against the procedures of
`refine/`, which are proved to agree with the model of `proofs/`. See
`docs/phase2.md` for the kernel, `docs/phase4.md` (section 4) for the
host adapter and section 5 for the typed facade and the sample, and
`docs/phase5a.md` for the shell, the port form and what they measure,
(sections 11 and 12) for the shell with connections and a child process and
the sample of the design's section 12.2.1, and (section 15) for the input
log written ahead of the outputs and the recovery from it after a crash.

## Layout

    kernel/              the crate `uar_kernel`: the Actor Kernel
      src/lib.rt         the state, its models, the procedures of section 4
                         of the Core Semantics (deliver to terminate), the
                         inputs of a tick (section 5), the host operations
                         (section 3.3) and a row of them; the actors are a
                         trait, `Actors<M, O, S>`, whose ghost member is
                         refine's `CActors`; the first state (refine's
                         `c_start`) and a row of operations from it. The
                         kernel is generic in the message type `M`, the
                         output type `O` and the actor state type `S`, each
                         bound only by `Drop`; messages and states are moved,
                         never copied. Two example actors: `Quiet` over
                         `u64`, and `Relay`, whose messages are a struct
                         that holds a `Vec`. Read-only queries for the
                         adapter: a worker's current generation
                         (`current_gen`, refine's `a_current`), the clock,
                         whether a step is under way, the runtime's id.
                         `Config::new` and `Shape::new` make the two
                         records that the operations read
      specs/Lib.antt     the names that the contracts cite, from the model
                         and from refine/; what the host operations are seen
                         as (`HostOp`)
      proofs/            the equations of refine's procedures, and the lemmas
                         on lists, added to the default tactic's rules;
                         Equations.antt for deliver, endGeneration, halt
                         and the host operations, Supervision.antt for
                         notify to terminate, Ticks.antt for the inputs
                         of a tick, Operate.antt for the host's tick and
                         a row of host operations, Start.antt for the
                         first state; Invariants.antt has the loops'
                         invariants and the recursions' sizes
    adapter/             the crate `uar_adapter`: the host adapter, which
                         depends on `uar_kernel`
      src/lib.rt         one round of the adapter (advance, deadlines,
                         replies, inputs by their policy, ticks, drain) and
                         a row of rounds, each with a contract equal to the
                         function of refine/src/Adapter.antt; the log is a
                         `Vec` of `Seen`, which holds nothing at run time
                         and which a contract sees as the host operations
                         done; the application's `read` is a trait,
                         `Reads<M, O>`, whose ghost member is refine's
                         `read`; an example, `Clock` (Adapting.antt's
                         `clock` and `read`), run from the first state
      specs/Lib.antt     the names that the contracts cite, from refine/;
                         what the adapter is seen as (`AView`) and how it is
                         refine's `AState` once given the actors (`a_full`)
      proofs/            the equations of refine's adapter, added to the
                         default tactic's rules, and the lemmas that an
                         inject that was not taken gives back the message
                         it was given (Equations.antt); the recursions'
                         sizes (Invariants.antt)
    facade/              the crate `uar_facade`: the typed facade of the
                         design's section 8.1, which depends on `uar_kernel`
                         (the kernel does not depend on it)
      src/lib.rt         a role's message type is a trait, `Part<E>`, with
                         an injection into the application's message type
                         `E` and a projection back; the declaration `Tree`
                         gives each place a role; `Addr<M>` is made only by
                         `Tree::addr`, at a place whose role is `M`'s, and
                         `Pid<M>` only by init; typed sends, a checked send
                         for an untyped `Dest`, and the step and init of a
                         typed handler (`Role`, `step_as`, `init_as`); each
                         contract is equal to the function of
                         refine/src/Facade.antt
      specs/Lib.antt     the names that the contracts cite, from refine/
      proofs/            a lemma that reads Rattle's `get` as refine's
                         `get_or`
    samples/jobs/        the crate `uar_jobs`: the sample of the design's
                         section 12.2 (supervised job processing), on the
                         facade and run by the adapter
      src/lib.rt         a dispatcher, two workers and an aggregator, each a
                         `Role` over its own message type; the application
                         `Jobs`, whose ghost member is refine's `j_actors`;
                         the tree, the rounds, and `run_jobs`, which runs
                         them from the first state and whose contract is
                         refine's `jobs_run` and the outputs computed for it
      specs/Lib.antt     the names that the contracts cite, from
                         refine/src/Jobs.antt
      proofs/            the equations of the sample's recursive functions
                         and the lemmas that the driver uses, added to the
                         default tactic's rules (Equations.antt); the
                         recursions' sizes (Invariants.antt)
    wire/                the crate `uar_wire`: the parts of a frame's body
                         (numbers as 8 bytes big-endian, kinds as 1 byte,
                         read at fixed places) and the bodies of the
                         kernel's observation events and host answers; no
                         functional contracts, checked to end and not panic
    samples/timer/       the crate `uar_timer`: the example that the shell
                         drives, two workers that ask for deadlines and
                         effects; `Driver`, whose `round` has refine's
                         `a_round` as its contract and whose `dt_for` turns
                         a clock reading into a logical step (1 ms a unit,
                         never back); taking the outputs, the discarded
                         replies and the events after a round; the bodies
                         of its messages, outputs, inputs and replies;
                         for recovery, an effect that may be retried
                         (`Effect`) and one to be done at most once
                         (`Once`), the effects still open after the log
                         (`answers`, `settle`, `issue`), what to do with
                         each (`lost`: retry it with the same id, or tell
                         its generation `Unknown`), and the clock's anchor
                         after recovery (`Driver::anchor`), each with a
                         contract
    samples/sensors/     the crate `uar_sensors`: the sample of the design's
                         section 12.2.1 (a system that reacts to events from
                         outside); a connection actor (also the child
                         process's actor) that opens on `Start`, fails when
                         lost and waits its backoff as a deadline, two
                         watchers (one a key, readings by the policy
                         `latest`) and a controller that hands out commands
                         with an effect id and a deadline; each function's
                         contract is refine/src/Sensors.antt's; `Driver`
                         (as in `uar_timer`), and `run_sensors`, which runs
                         refine's scripted rounds and whose contract is
                         refine's `sensors_run` and the values computed for
                         it by `refl`; the bodies of its messages, outputs,
                         inputs, replies, readings and statuses
    samples/feed/        the crate `uar_feed` (docs/phase5a.md section 16),
                         with its own spec (`specs/Lib.antt`): a WebSocket
                         connection actor that opens when its pacer says,
                         subscribes its keys each generation, pings on its
                         own deadline and fails when no pong came; a pacer
                         that keeps the backoff, its reset and a jitter
                         made from a logged seed across generations; two
                         watchers and a controller that sends HTTP
                         requests (retried with the same id, or at most
                         once) with a deadline; what to do with an effect
                         left open after a fall (`lost`); each function's
                         contract is the spec's; the bodies of the frames,
                         the readings from WebSocket messages, the HTTP
                         request and the reading of its answer
    shell/               the executable `uar_shell` (form (b)): the main
      src/main.rt        and its rounds in Rattle: wait for inputs up to the
                         next deadline, read the clock, round, hand effects
                         to the executor and the rest to stdout; also the
                         input log (`UAR_LOG`), handed to the OS before a
                         round's outputs go out (`UAR_SYNC`), its replay
                         (`replay FILE`), the recovery from an existing
                         log (replay, then the open effects by the
                         application's `lost`, then on) and the in-process
                         measurement (`bench N`)
      host.rs            the outside Rust: eleven functions and one type,
                         each an axiom (docs/phase5a.md sections 2 and
                         15.8); a stdin reader thread and a fake effect
                         executor, or effects to stdout for an executor
                         outside (`UAR_EFFECTS=stdout`); a SIGKILL (or
                         another signal) of its own at a chosen point, for
                         tests (`UAR_CRASH`); the stop signals taken by one
                         thread with `sigwait`, a background fdatasync of
                         the log, a fdatasync before every exit and before
                         the abort of a panic (docs/phase5a.md section 17)
      drive.py           T-20, T-21, T-22, the stdin round trip (with the
                         log and each `UAR_SYNC`), the crash tests of
                         recovery, with an executor outside that dedups
                         by effect id, the stop signals (`signals`) and
                         the background sync (`bgsync`), checked with
                         strace when it is there
    port/                the executable `uar_portform`: the port form, one
                         host operation per frame and its answer and events
                         back; `frames.rs` reads and writes frames (two
                         axioms); `drive.py` plays T-11 through the frames
                         and checks it against the link form (T-24), and
                         measures the round trip
    netshell/            the executable `uar_netshell` (form (b)): the
      src/main.rt        sample `uar_feed` on a WebSocket connection (ws://
                         or wss://), HTTP requests and the clock; the main
                         hands in `Start` and the pacer's seed when an init
                         ends, runs the effects `Open`, `Send`, `Ping`,
                         `Command`, `Once` and `Cancel`, and closes what
                         belonged to a generation that ended; skips rounds
                         in which nothing happens; the input log written
                         ahead, recovery from it (the live connection's
                         generation is told `Lost(8)`), its replay, the port
                         form (`port`) and one connection check (`probe`)
      sensors/src/main.rt  the executable `uar_netshell_sensors`: the
                         sample `uar_sensors` on a framed connection (TCP or
                         TLS), a child process and the clock, as before
                         (docs/phase5a.md sections 11 and 12)
      host.rs            the outside Rust of both: seventeen functions and
                         one type for `uar_netshell`, eleven and one for
                         `uar_netshell_sensors`, each an axiom
                         (docs/phase5a.md sections 11.9 and 16.9); threads
                         for stdin, the connection, each HTTP request and
                         the child process, one bounded channel
                         (`UAR_CHANNEL`) to the main thread; rustls,
                         webpki-roots, tungstenite and httparse through
                         crate_universe (`Cargo.toml`, `Cargo.lock`,
                         `crates.MODULE.bazel`); a panic anywhere aborts,
                         after a fdatasync of the log; stop signals as in
                         `shell/`, and a close frame 1001 on the WebSocket
                         at exit
      actuator.py        the child process: answers commands
      reference.py       a separate model of the sample's decisions, checked
                         against an input log
      certs.sh           certificates for the TLS servers on 127.0.0.1
      drive.py           for `uar_netshell_sensors`: reconnection and
                         escalation, the sample, a burst against a small
                         channel, the port form, the connection check,
                         panics, the hand-off time
      feed.py            for `uar_netshell`: a WebSocket server and an HTTP
                         server on 127.0.0.1; subscription, resubscription,
                         keepalive, oversize messages, close frames, backoff
                         and jitter, HTTP answers, deadlines and refusals,
                         recovery after SIGKILL, stop signals and panics
                         (`signals`), latency; each run's log
                         replayed and played again in the port form
    logic/               the model and refine/ as AnTT libraries, added to
                         Rattle's logic; their src/ is copied at sync
    negative/mutants.sh  copies of a crate, each wrong in one place, that
                         the build has to refuse; among them, actors and
                         `read`s whose methods do not end (T-12 of the
                         design)

## Environment of the shells

Both shells (`uar_shell`, `uar_netshell`, `uar_netshell_sensors`) read:

    UAR_LOG=FILE              write the input log to FILE; if FILE exists and
                              is not empty, recover from it first
    UAR_SYNC=none|data|full   how a round's log record is kept before its
                              outputs go out. `none` (the default): write(2),
                              into the OS page cache; a process kill (even
                              SIGKILL) loses nothing logged, a power loss or an
                              OS crash may lose the last rounds. `data`:
                              fdatasync per round with inputs or outputs;
                              `full`: fsync. Any other value: exit 64
    UAR_SYNC_INTERVAL_MS=N    with `none`, a background thread fdatasyncs the
                              log every N ms (default 1000; 0 turns it off);
                              this bounds what a power loss can take
    UAR_STOP_GRACE_MS=N       after a stop signal (SIGTERM, SIGINT, SIGHUP,
                              SIGQUIT, SIGPWR, SIGXCPU), how long the main
                              loop may take to end its round (default 5000;
                              0: no limit); after that, or on a second
                              signal, the log is fdatasynced and the shell
                              exits with 65

On a stop signal the shell takes no new input, ends the current round
(outputs handed out, the round marked), fdatasyncs the log, closes its
connections and children and exits with 128 + the signal number. It does
not shut the kernel down: a restart recovers and goes on as after a crash.
Every other exit fdatasyncs the log too, and a panic does so before it
aborts (docs/phase5a.md section 17).

## Building

Rattle builds on x86-64 Linux only, so this is built on the VM, inside the
upstream workspace, as `//uar/runtime/...`.

    spike/rattle/vm.sh sync
    spike/rattle/vm.sh build //uar/runtime/kernel:uar_kernel
    spike/rattle/vm.sh build //uar/runtime/adapter:uar_adapter
    spike/rattle/vm.sh build //uar/runtime/facade:uar_facade
    spike/rattle/vm.sh build //uar/runtime/samples/jobs:uar_jobs
    spike/rattle/vm.sh build //uar/runtime/wire:uar_wire
    spike/rattle/vm.sh build //uar/runtime/samples/timer:uar_timer
    spike/rattle/vm.sh build //uar/runtime/shell:uar_shell
    spike/rattle/vm.sh build //uar/runtime/port:uar_portform
    spike/rattle/vm.sh build //uar/runtime/samples/sensors:uar_sensors
    spike/rattle/vm.sh build //uar/runtime/samples/feed:uar_feed
    spike/rattle/vm.sh build //uar/runtime/netshell:uar_netshell
    spike/rattle/vm.sh build //uar/runtime/netshell/sensors:uar_netshell_sensors
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh'
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh NAME...'   only these

The shell and the port form are run on the VM too, from the workspace
(`bazel-bin` is the upstream workspace's):

    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell t20'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell t21'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell log /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell recover /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell signals /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell bgsync /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/port/drive.py bazel-bin/uar/runtime/port/uar_portform t24'
    spike/rattle/vm.sh sh 'bazel-bin/uar/runtime/shell/uar_shell bench 100000'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell pipe 100000'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell pipe 100000 /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/shell/drive.py bazel-bin/uar/runtime/shell/uar_shell pipe 10000 /tmp data'
    spike/rattle/vm.sh sh 'python3 uar/runtime/port/drive.py bazel-bin/uar/runtime/port/uar_portform bench 100000'

The shells with connections make their own certificates and servers, all
on 127.0.0.1; only `probe` with a host name goes outside, for one TLS
handshake. `uar_netshell` (WebSocket and HTTP):

    spike/rattle/vm.sh sh 'bash uar/runtime/netshell/certs.sh /tmp/uar-certs'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/feed.py bazel-bin/uar/runtime/netshell/uar_netshell ws ws /tmp/uar-certs /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/feed.py bazel-bin/uar/runtime/netshell/uar_netshell ws wss /tmp/uar-certs /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/feed.py bazel-bin/uar/runtime/netshell/uar_netshell http /tmp/uar-certs /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/feed.py bazel-bin/uar/runtime/netshell/uar_netshell recover /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/feed.py bazel-bin/uar/runtime/netshell/uar_netshell signals /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/feed.py bazel-bin/uar/runtime/netshell/uar_netshell latency /tmp'

`uar_netshell_sensors` (framed connections and a child process):

    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors links tcp /tmp/uar-certs'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors links tls /tmp/uar-certs'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors sample /tmp/uar-certs /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors burst /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors port'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors panic /tmp'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors handoff'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors probe /tmp/uar-certs'
    spike/rattle/vm.sh sh 'python3 uar/runtime/netshell/drive.py bazel-bin/uar/runtime/netshell/sensors/uar_netshell_sensors probe /tmp/uar-certs example.com:443'
