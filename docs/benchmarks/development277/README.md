# From photon arrival times to UTC exposure windows

[Measurements and intervals](REPORT.md) · [Interactive comparison](results.html) ·
[Reproduction protocol](METHOD.md) · [Boundary cases](BOUNDARIES.md)

The application reads a weekly Fermi LAT FITS file spanning the 2016 leap
second. For each photon it produces a start, midpoint and end in UTC.
A complete one-minute window must fit inside a single good-time interval.
The three prefixes share data. The largest reads 3,776,789 events,
creates 11,330,367 timestamps and accepts 3,685,073 windows.

The optimized run measured **5.38×, 7.94× and 8.27×** versus stock
Astropy. All three stock controls passed. At full size the median fell
from 5.774 to 0.698 seconds. Peak RSS including validation rose from
477 to 545 MiB. The performance target of 100× remains unmet.

An earlier version recalculated each duration for every row. On the
first hosted run it was faster than stock but slower than the prior
adapter at all three sizes. The new Rust loop computes the split once
per column. On the second hosted run it beat the prior adapter by
1.13–1.15×. The runners differed. These are within-run comparisons.

These comparisons use `accelerate_time_scales()` on the original Astropy
classes. Stock and control are two independent Astropy executions. Prior
uses the adapter from before UTC addition was accelerated. The earlier
code already accelerates some operations within the stock operator.
Current uses the new adapter. Within a run the two accelerated arms use
the same release binary. They install and remove the scope on the clock.

## Which records support each statement?

| Series | Retained processes | Interpretation |
|---|---:|---|
| [Optimized](reused.json) · [job](https://github.com/BowangLan/rastropy/actions/runs/49684704363/job/153042895919) | 108 + 8 | Three Fermi sizes and separate untimed schedule diagnostics |
| [Initial](initial.json) · [job](https://github.com/BowangLan/rastropy/actions/runs/49681458344/job/153031587733) | 112 | Three Fermi sizes and four checks of the original scheduling failure |
| [Local](local.json) | 64 | All 20 audit processes, all 32 medium timings and the first 12 large timings |

For each complete Fermi size the 36 processes consist of four dispatch
audits and eight matched rounds of four timed processes. The three local
[interruptions](interruptions.json) returned 143. Their causes are
unknown. The first two resumes kept the accepted prefix. After the third
interruption we froze the local run. Its medium stock/control interval was
0.314–1.672, far outside the required 0.95–1.05. The incomplete large
series, all audit timings and all scheduling times are excluded. The
GitHub runner study began before the local medium case completed.
Separate runs cannot be pooled. The repository retains every completed
and accepted record, including the regression.

The [photon implementation](photons.py) checks the two UTC Julian-date
components, exact masks and storage properties. Every accepted process
agreed with its stock reference. All three data sets produced identical
products across the three series. The independent calculation in mission
elapsed seconds also agreed at every event. This is empirical evidence.
[Exact translated endpoints](BOUNDARIES.md) give a counterexample to
universal agreement of those two algorithms even with stock Astropy.

The offline archive checks resolve the adapter against the
[measured source](measured/src/rastropy/time/_scales.py) from
[the original revision](https://github.com/BowangLan/rastropy/commit/0ee713c00db01384cd0b30ee90b0ee62cf98743a).
All three measurements used the same adapter bytes. The [later
boundary replay](../development282/boundaries.json) adds three scalar
day operations to the dispatch log. Its arrays and decisions still
match [the earlier record](boundaries.json).

## Scheduling and upstream tests

The [original tutorial](../../../benchmarks/observing_schedule.py) reaches
the same `NameError` on line 322 in the four arms. The variant changes two
statements. Its local check agreed with the previous observation, including
1,808 constraint evaluations and eight sets of plotted curves. It recorded
4,512 native UTC additions and 103 subtractions. The locked first hosted
run stopped on the corrected tutorial's **stock** historical check after
the Fermi measurements. No adapted worker record was saved there.

The [separate diagnostic](diagnose.py) compared all four arms on the
second hosted runner. They agreed on all selected observations under
the [plot order rules](METHOD.md). The original matched the historical
reference too. In the corrected tutorial the fourth and sixth schedule
snapshots differed from that reference. Both were PriorityScheduler
outputs with 31 slots and 11 observing blocks. The hashes of the slot
contents differed. Table digests, constraints, scores and normalized
plot curves agreed. The record cannot identify the individual slot
fields responsible or establish the cause of the earlier runner's
failure. No scheduling speedup is claimed.

The [installed Astropy tests](upstream.py) run in two new interpreters.
The [recorded comparison](upstream.json) matched every selected test
identifier, setup, call and teardown outcome, captured skip and expected
failure reason, and 12 warning categories and messages. Of 992 cases,
960 passed, 23 skipped and nine were expected failures on each side.
Six remote-data tests were deselected. Dispatch recorded 70 UTC and 206
continuous-scale additions or subtractions. Passing tests can include
delegation. The check excludes warning locations and does not prove
identity of internal state or every floating-point input. The
[arithmetic contract](../../time-offsets.md) describes the remaining
assumptions. None of these cases earns an additional project vote in the
[workflow mix](../../workflow-mix.md).

## Verify the records

Start at the repository root with the locked Python 3.12 environment.
These checks use the archived observations and require no astronomy
downloads. They reconstruct all process records from shared fields,
recompute hashes and statistics, and run the deliberate alteration tests.
The two GitHub job logs contain SHA-256 digests of the complete worker
exports. Their file names and JSON values are reconstructed and compared
to those digests. These checks establish internal consistency. They
cannot independently establish the truth of a worker's clock.

```bash
export PYTHONPATH="$PWD"
study=docs/benchmarks/development277
uv run --locked --no-sync python -B "$study/archive.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify_archive.py"
node "$study/check_chart.mjs"
uv run --locked --no-sync python -B "$study/upstream.py"
```

## Repeat on Linux

Use a full Git clone, uv, Rust, a C compiler, curl, unzip and an eligible
CPU. The [driver](replay.sh) pins the interpreter, verifies the source
downloads, builds and checks a wheel, and reads the earlier adapter from
Git history. It uses a single CPU, single-thread numerical libraries,
fresh interpreters and a deterministic arm order. Keep several GiB free
for the inputs, environments and compilation. Network access is used for
dependencies and input downloads. The workload workers disable live
Astropy data retrieval.

```bash
study=docs/benchmarks/development277
out=$(mktemp -d)
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
bash "$study/replay.sh" "$out" "$cpu" medium large super
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/report.py" --fresh "$out/workers" --photons
bash "$study/replay.sh" "$out" "$cpu" --diagnose
```

For the strict historical test use `bash "$study/replay.sh" "$out" "$cpu"`.
This also attempts scheduling timings if the reference agrees. Use a fresh
directory for each checkout and machine. A changed or missing output stops
the run. The [workflow](../../../.github/workflows/utc-windows.yml) also
supports manual execution. Its scheduling step diagnoses parity separately
and never publishes a scheduling speed.
