# runtime

The Rattle code of UAR. Its contracts are stated against the procedures of
`refine/`, which are proved to agree with the model of `proofs/`. See
`docs/phase2.md` for the kernel and `docs/phase4.md` (section 4) for the
host adapter.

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
                         whether a step is under way, the runtime's id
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
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh'
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh NAME...'   only these
