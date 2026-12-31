# refine

AnTT sources that stand between the model (`proofs/`) and the Rattle code.
The model counts in unary numbers and names a worker by a value of an
abstract type. Rattle code counts in machine numbers, which a contract sees
as AnTT's native numbers, and names a worker by its place in a table. Here
the procedures of the model are written a second time over native numbers
and lists, and each is proved to do what the model's procedure does.

The contracts of the Rattle code are to be stated against the functions of
`src/Kernel.antt`. See `docs/phase2.md`.

## Layout

    antt-project.json    project manifest; mounts the standard library, the
                         library of native numbers and the model, and turns
                         on the `nat` extension
    src/Lib.antt         root module; names every other module
    src/Numbers.antt     a native number as a unary one; the model's tests
                         and operations on numbers agree with the native ones
    src/Kernel.antt      the state and the procedures over native numbers
    src/Sim.antt         how a specification of the model is numbered
                         (`Frame`), and how a state of the kernel stands for
                         a state of the model (`Sim`)
    src/Deliver.antt     deliver keeps `Sim` and answers the same
                         (`deliver-sim`)
    src/Halt.antt        endGeneration and halt keep `Sim` and observe the
                         same (`ended-sim`, `halt-sim`)
    src/Sample.antt      the tree of the model's example, numbered; deliver
                         and halt on it, evaluated

## Checking

The workflow `.github/workflows/antt.yml` checks this project after
`proofs/`, with a cache of its own, and runs the mutants of
`tests/negative/antt/refine.mutants`.

    cd refine
    ../../rattle/antt/target/release/antt check src
