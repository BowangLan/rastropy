# A three-lens cosmology notebook in 1.75 seconds on one CPU

The [original lenstronomy notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
simulates three time-delay lenses, runs a 100-walker sampler and draws
a corner plot. Median elapsed time fell from **182.19 s to 1.75 s**
with the [opt-in emcee scope](../../lens-ensembles.md). The median paired
speedup on one CPU was **104.280×** with a 95% bootstrap interval
of **103.104–105.081×**. This is the first of the
[ten selected projects](../../workflow-mix.md) to meet the predeclared
speed criterion. The engineering target requires nine. The fraction
of astronomers who use this workload is unknown.

See the [timing tables](REPORT.md), [interactive comparisons](results.html),
[protocol](METHOD.md) and [proof obligations](PROOF.md). Open the HTML
file locally to change the comparison or timing boundary.

## What changed

The [previous implementation](../development297/README.md) already
batches proposals in emcee. This build computes the 21 powers needed
by each distance interval once per batch. It also evaluates several
density queries in parallel instructions, adding each query's samples
in the original order. The code can share unscaled areas in the
fixed-matter scans. The notebook varies the matter fraction.

The benchmark compared the original packages, a repeat stock control,
the previous build and the current build on the same logical CPU.
Only a separate parallel comparison used four CPUs. The notebook
runner reported an AMD EPYC 9V74, glibc 2.43 and eight density lanes.
The new build ran **1.964×** faster than the previous build on that
host. Against stock the four-CPU speedup was 141.456×, with a median
3.52 s of process CPU time, compared with 1.75 s of CPU time for one
worker. Neither the four-CPU result nor the 112.727× sampling-cell
result changes the score.

All ten full single-CPU stock comparisons exceeded 100× individually.
The 95% interval for stock divided by a second copy of stock was
0.989–1.003×. The full clock includes simulation, scope setup and
exit, sampling and rendering. It excludes interpreter startup, initial
imports, downloads, compilation, audit tracing and output validation.
Ten rounds on one machine describe variation within this job. The
narrow margin above 100× may disappear on another processor, in
particular when a different math library requires the scalar path.

## Evidence for parity

The comparison uses Astropy 7.2.4, lenstronomy 1.14.0, hierArc 1.1.2,
emcee 3.1.6, NumPy 2.4.6 and SciPy 1.17.1. The
[earlier dependency failure](../development264/lensing/README.md) with
lenstronomy 1.14.1 remains recorded. This measurement applies to the
compatible versions and a scoped acceleration of a downstream sampler.

All 55 notebook visits agreed on the recorded observations, including
10,000 retained samples and their log probabilities, percentiles,
rendered pixels, warnings and terminal random state. The first five
visits also compared the ordered digests of 17,939 grids, 53,817 lens
terms and 200 sampler moves. Each move included accepted walkers,
coordinates, scores and both random generators. The instrumented
accelerated runs each recorded 401 native calls.

All 96 scan scores passed the independent numerical check. The largest
absolute discrepancy in log density was 4.34 × 10⁻¹³ or less. Within
each task the accelerated observations matched stock exactly. The
stock observations also matched the previous experiment for all four
tasks. Earlier [processor sensitivity checks](../development297/README.md)
did find differences. The exponential comparisons are empirical and the
arithmetic proofs conditional. Hidden state and universal bit identity
remain unverified.

## Published chains

Each scan evaluates 32 cosmologies on the full data file. The complete
clock includes scope entry, parsing, fitting and evaluation. Times
below come from the one-CPU comparisons with stable stock controls.
All 165 scan processes agreed with stock on their respective hosts.

| Data | Rows | Stock / current | Previous / current | Vector width |
|---|---:|---:|---:|---:|
| J1206 | 67,570 | 7.926× | 1.110× | 4 |
| RXJ1131 | 500,000 | 4.407× | 1.216× | 8 |
| PG 1115 | 3,626,960 | 3.004× | 1.269× | 8 |

Even zero time for fitting and evaluation would miss 100× on every
round of these three scans. The median time outside that stage was
60, 263 and 483 ms respectively. For J1206 the paired ratio was
54.185× after file parsing and 7.926× with the full cost included.

CPU scheduling affects interpretation. On RXJ1131 each single-CPU
configuration used roughly 0.48 CPU seconds per elapsed second.
With four CPUs the median setup and parsing stage fell from 263 to
127 ms even though that stage runs the same reader. The full
parallel ratio includes this difference in available CPU time. It
cannot isolate the benefit of parallel numerical work. On one CPU
the ratio of stock to current process CPU time was 4.405×, close to
the elapsed-time ratio of 4.407×. The other two scan jobs showed
nearly one CPU second per elapsed second in each single-CPU arm.
These are separate jobs with different machines and lens data.
They do not measure scaling as a function of row count alone.

The scans contribute zero additional project votes. They use an
unweighted density and the collaboration's public samples. They
are software experiments and carry no claim about cosmological
parameter estimates.

## Audit and reproduce

The [hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50007964437)
built the [current code](https://github.com/BowangLan/rastropy/commit/96c07897e5f2b8b5b7d4a09a2e0ab3b204eb8c93)
and [its parent](https://github.com/BowangLan/rastropy/commit/a13bf974ec0cd4f4bd0a30e4d419d7f9255328ae)
with the same toolchain on each runner. The Python code for the
accelerated scope was unchanged. Each task has its own two builds
and stock measurements. The [notebook](notebook.json), [J1206](medium.json),
[RXJ1131](large.json) and [PG 1115](super.json) records contain the
individual clocks, observations and build digests. The
[checksums](pins.json) identify these records.

Use a full clone for `--git`. It checks the parent commit, the changes
under the package and build paths, and all 50 recorded source hashes.
Omit that flag to verify the archives in a shallow clone. Use uv,
Node, a Rust toolchain and Bash. After installing the dependencies the
archive checks can run offline.

```bash
set -euo pipefail
export PYTHONPATH="$PWD"
study=docs/benchmarks/development298
uv sync --locked --python 3.12.16
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/summarize.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --locked --no-sync python -B "$study/table.py" | cmp - rust/src/lens_ensemble/exp_table.rs
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_lens_lanes.py
```

The [verifier](audit.py) checks dependencies, CPU assignments, binary
identities, numerical observations, call counts, balanced order,
phase totals, and all plotted estimates. It tests 108 deliberately
corrupted records, bypassing their outer file hashes. The independent
scores come from a [separate implementation](../development297/science.py).
The archive preserves hashes of long arrays and trace streams. They
allow comparison with a rerun but cannot reconstruct the original
samples or moves.

### Fresh timing runs

Use a clean Linux x86-64 checkout with at least two logical CPUs,
uv, Rust, curl, unzip and taskset. The driver may fetch the parent
commit if missing. It builds release wheels and installs them in
separate directories. To measure the exact code in the report, use
a separate worktree at the measured commit and keep the current checkout
for analysis. A full run requires 220 fresh interpreters. A subset such
as `medium` works with the same reporting command. Allow several hours
for the full notebook on a single host.

```bash
set -euo pipefail
study=docs/benchmarks/development298
out=$(mktemp -d)
git worktree add --detach "$out/source" 96c07897e5f2b8b5b7d4a09a2e0ab3b204eb8c93
(
    cd "$out/source"
    for task in medium large super notebook
    do
        bash "$study/measure.sh" "$task" "$out/data/$task"
    done
)
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/summarize.py" \
    --fresh "$out/data" > "$out/comparison.md"
```

The last command uses the current checkout and the environment from
the audit instructions. For a comparison of the current tree against
the same parent, run the loop directly in this checkout with a new
output directory. Keep the recorded driver and wrappers compatible.
The [earlier reproduction guide](../development297/README.md#rerun-with-fresh-processes)
also shows how to recompute the independent reference from the three
input files.
