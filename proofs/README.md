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
model computes for a concrete input (`antt nf src/Spike.antt demo-events`),
and runs the mutation tests in `tests/negative/antt/mutants.sh`: copies of
this directory with the model broken, each of which must be refused.
