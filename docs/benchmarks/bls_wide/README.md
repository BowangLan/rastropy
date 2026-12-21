# Can the same CPU check more eclipse windows at once?

The ordinary Linux x86-64 wheel uses AVX2 on supported dense
Astropy searches. An experimental build processes eight observation
times per group and tests 16 possible box starts per comparison using
AVX-512F. The period grid, bin decisions and final scores stay in
binary64. [Why a tie must survive](PROOF.md) ·
[How we compare the two builds](METHOD.md)

| Work per vector | Existing AVX2 | Trial AVX-512F |
|---|---:|---:|
| Phase folds | 4 observations | 8 observations |
| Score bounds | 8 windows | 16 windows |

These counts describe instructions. They do **not** predict a speedup.
Accumulating observations in order, exact scoring and work in Python
still take time. See [the previous complete grid comparison](../bls_screen/README.md)
for measured search times against stock Astropy.

## Where did it save time?

**Using the reported magnitude errors made the biggest difference.**
On one AMD machine the weighted likelihood search took 1.342 CPU
seconds with AVX2 and 1.201 with AVX-512. With equal weights the
same comparison took 1.116 and 1.096 seconds, below our threshold for
a clear gain. Both weighted settings cleared it on all three machines.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="AVX2 divided by AVX-512 CPU time. Across all four searches, AMD EPYC measured 1.074× and two Intel Xeon machines measured 1.048× and 1.053×. The first Intel result was inconclusive.">
</picture>

Dots farther right mean a larger gain. “Errors” weights each observation
by its inverse variance. “Equal” gives each the same weight. A and B
are separate jobs on Intel Xeon 8573C processors. The overall result
uses all four settings together. Each interval covers variation across
eight rounds on one machine. The rule requires a median above 1.05,
a lower bound above 1 and stable repeats.

[Times and controls](REPORT.md) · [All visits](visits.csv) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_wide/compare.html)
and open it locally to change the score, weights or clock.

All three [jobs](records.json) ran 26 native tests each. The Astropy
reference, the existing Rust implementation and the experimental one
agreed on all eight output arrays, first peaks and eclipse masks on
**2,162,688 trials per pass**. We checked all 39 visits per job and
recomputed the shared reference with stock Astropy. The two qualifying
overall results and absence of stable regressions meet the [rule](METHOD.md)
for testing complete grids. This sample alone cannot establish a gain
on a complete search or a discovery rate.

The [complete grids](../bls_complete/README.md) have since been
tested on the same 33 systems. Both weighted settings cleared
the 5% threshold there. Neither equal-weight setting did.

Recheck the saved inputs, results and plots in a full clone. The
second command reruns all the sampled Astropy searches.

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_wide.charts --git --check
uv run --locked --no-sync python -m docs.benchmarks.bls_wide.verify --git --refit
```

## What is being tested?

Before measuring complete grids, select 8,192 existing periods per
frequency range on [each of 33 ZTF systems](../keller_sample/README.md).
Repeat the same searches using both objectives, each with and without
the reported magnitude errors. All four variants must reproduce the
Astropy arrays, first maxima and eclipse masks on their own inputs.
Results across variants can differ.

The 2,162,688 trials in one pass comprise 2,156,728 eligible dense
periods and 5,960 sparse periods. The [study code](study.py) computes these
counts from the data and verifies the counter from the experimental
build. The ordinary build has no such counter.

The trial is disabled in ordinary builds. To check [the numerical
bounds](bounds.py) and [the design](../../../tests/test_bls_wide_design.py)
use the [locked uv environment](../../../README.md#install-with-uv).

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_wide.bounds
uv run --locked --no-sync python -m pytest -q tests/test_bls_wide_design.py
```

## Reproduce the hardware check

From a clean checkout of [the timed revision](https://github.com/BowangLan/rastropy/tree/41f473ae8e91ceed06f06e6c86aaf0e9ec6d117a)
on Linux x86-64, use Rust 1.100.1 and uv 0.13.13.
Each command needs a fresh output directory. The script creates it.

```sh
bash docs/benchmarks/bls_wide/measure.sh /tmp/bls-wide-practice practice
bash docs/benchmarks/bls_wide/measure.sh /tmp/bls-wide-measure measure
```

The untimed rehearsal uses two systems and 257 frequencies per range.
On CPUs without the required features, the trial build must record
zero wide periods in rehearsal. The second command records only hardware
status on such machines. On compatible machines, it first runs the
native edge-case tests. The [journal](run.py) preserves every worker
launch, and the [worker](worker.py) checks the returned arrays and
caller state outside the timing intervals.
