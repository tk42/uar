# runtime

The Rattle code of UAR. Its contracts are stated against the procedures of
`refine/`, which are proved to agree with the model of `proofs/`. See
`docs/phase2.md` for the kernel, `docs/phase4.md` (section 4) for the
host adapter and section 5 for the typed facade and the sample.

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
    logic/               the model and refine/ as AnTT libraries, added to
                         Rattle's logic; their src/ is copied at sync
    negative/mutants.sh  copies of a crate, each wrong in one place, that
                         the build has to refuse; among them, actors and
                         `read`s whose methods do not end (T-12 of the
                         design)

## Building

Rattle builds on x86-64 Linux only, so this is built on the VM, inside the
upstream workspace, as `//uar/runtime/...`.

    spike/rattle/vm.sh sync
    spike/rattle/vm.sh build //uar/runtime/kernel:uar_kernel
    spike/rattle/vm.sh build //uar/runtime/adapter:uar_adapter
    spike/rattle/vm.sh build //uar/runtime/facade:uar_facade
    spike/rattle/vm.sh build //uar/runtime/samples/jobs:uar_jobs
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh'
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh NAME...'   only these
