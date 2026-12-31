# proofs

AnTT sources for the UAR abstract model and its proofs. They do not depend
on the Rattle implementation.

## Layout

    antt-project.json    project manifest; mounts the AnTT standard library
    src/Lib.antt         root module; names every other module
    src/Smoke.antt       toolchain smoke test (to be removed)
    src/Spike.antt       Phase 0 spike: a reduced Core Semantics (two workers,
                         mailboxes, round robin), one invariant, bounded wait,
                         and an evaluation on a concrete input
    src/Uar.antt         the model of docs/semantics.md; its modules:
    src/Uar/Types.antt     static parameters, the policy function, the state
    src/Uar/Io.antt        inputs, outputs, observations
    src/Uar/Queue.antt     the run queue, with its lemmas
    src/Uar/Update.antt    a function changed at one argument
    src/Uar/Step.antt      the procedures and the transition function
    src/Uar/Model.antt     `unfolding model`: all that the model computes with
    src/Uar/Cases.antt     case analysis on a test
    src/Uar/Tree.antt      what a declared tree must satisfy; subtrees
    src/Uar/Outputs.antt   proof of I-12, and of S-11 for rows of inputs
    src/Uar/Running.antt   proof of I-5 and I-7
    src/Uar/Due.antt       proof of I-6
    src/Uar/Progress.antt  TickBegin begins a step for a worker of the queue
    src/Uar/Local.antt     invariants that speak of one worker at a time
    src/Uar/Mailbox.antt   proof of I-4 and of the bound of I-3
    src/Uar/Subtree.antt   proof of I-9
    src/Uar/Down.antt      proof of I-8
    src/Uar/Moves.antt     the changes of the model one at a time; every transition is a row of them
    src/Uar/Bounds.antt    proof of I-1 and I-11
    src/Uar/Budget.antt    proof of I-10
    src/Uar/Later.antt     proof of S-1
    src/Uar/Numbers.antt   proof of I-2 and of the order of I-3
    src/Uar/Began.antt     proof of S-2, S-3 and S-4
    src/Uar/Exits.antt     proof of S-6
    src/Uar/Restarts.antt  proof of S-7 and S-9
    src/Uar/Renewed.antt   proof of S-10
    src/Uar/Pending.antt   proof of S-5
    src/Uar/Window.antt    proof of S-8
    src/Uar/Waiting.antt   proof of BW-1
    src/Uar/Handing.antt   proof of BW-2
    src/Uar/Delivery.antt  proof of BW-3
    src/Uar/Drained.antt   proof of S-11
    src/Uar/Host.antt      host operations; none of their inputs is refused
    src/Uar/Example.antt   a small tree, and runs of the model on it
    src/Uar/Nested.antt    a tree of two levels, and runs of the model on it

`docs/phase1.md` records what is modelled, what is proved, and what is not.

## Checking

The standard library is mounted at `../../rattle/antt/lib`, so the upstream
repository must be checked out next to this one:

    <dir>/uar       this repository
    <dir>/rattle    https://github.com/anthropics/rattle at the pinned commit

The pinned commit is `RATTLE_SHA` in `.github/workflows/antt.yml`. With AnTT
built there (`cargo build --release -p antt -p antt-core` in `rattle/antt`):

    cd proofs
    ../../rattle/antt/target/release/antt check src

Exit status 0 means every declaration was accepted with no holes.

The `antt` workflow runs this on every push that touches `proofs/` and
records the environment (kernel, CPU, toolchain) in the run summary. It also
re-checks the main results with the slow kernel, prints the events that the
models compute for concrete inputs (`antt nf src/Uar/Example.antt
scenario-log`), and runs the mutation tests in
`tests/negative/antt/mutants.sh`: copies of this directory with a model
broken, each of which must be refused.
