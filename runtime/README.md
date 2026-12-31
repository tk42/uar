# runtime

The Rattle code of UAR. Its contracts are stated against the procedures of
`refine/`, which are proved to agree with the model of `proofs/`. See
`docs/phase2.md`.

## Layout

    kernel/              the crate `uar_kernel`: the Actor Kernel
      src/lib.rt         the state, its models, the procedures of section 4
                         of the Core Semantics (deliver to terminate), the
                         inputs of a tick (section 5), and the host
                         operations other than tick
      specs/Lib.antt     the names that the contracts cite, from the model
                         and from refine/
      proofs/            the equations of refine's procedures, and the lemmas
                         on lists, added to the default tactic's rules;
                         Equations.antt for deliver, endGeneration, halt
                         and the host operations, Supervision.antt for
                         notify to terminate, Ticks.antt for the inputs
                         of a tick; Invariants.antt has the
                         loops' invariants and the recursions' sizes
    logic/               the model and refine/ as AnTT libraries, added to
                         Rattle's logic; their src/ is copied at sync
    negative/mutants.sh  copies of the crate, each wrong in one place, that
                         the build has to refuse

## Building

Rattle builds on x86-64 Linux only, so this is built on the VM, inside the
upstream workspace, as `//uar/runtime/...`.

    spike/rattle/vm.sh sync
    spike/rattle/vm.sh build //uar/runtime/kernel:uar_kernel
    spike/rattle/vm.sh sh 'bash uar/runtime/negative/mutants.sh'
