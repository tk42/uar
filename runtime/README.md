# runtime

The Rattle code of UAR. Its contracts are stated against the procedures of
`refine/`, which are proved to agree with the model of `proofs/`. See
`docs/phase2.md`.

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
                         that holds a `Vec`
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
    logic/               the model and refine/ as AnTT libraries, added to
                         Rattle's logic; their src/ is copied at sync
    negative/mutants.sh  copies of the crate, each wrong in one place, that
                         the build has to refuse; among them, actors whose
                         methods do not end (T-12 of the design)

## Building

Rattle builds on x86-64 Linux only, so this is built on the VM, inside the
upstream workspace, as `//uar/runtime/...`.

    spike/rattle/vm.sh sync
    spike/rattle/vm.sh build //uar/runtime/kernel:uar_kernel
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh'
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh NAME...'   only these
