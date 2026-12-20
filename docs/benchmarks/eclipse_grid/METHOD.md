# Repeating million-period eclipse searches

## Scientific question

Does [Astropy’s fast box least squares likelihood search](https://docs.astropy.org/en/stable/timeseries/bls.html)
give the same scientific answer with **one Rust worker** across complete
frequency grids, and how much time and memory does a single source cost?

The [exploratory searches](../keller-bls/README.md) provided the inputs
and first recovery tests. This repeat uses the same spacing as equation 1
and the two duration grids in [Keller et al. (2022), section 3.1](https://arxiv.org/abs/2105.14028).
The implementation choices and source preparation are fixed in the
[original driver](../../../benchmarks/keller_bls.py). No survey-wide
filtering, full survey timing or GPU comparison is implied.

| Case | Source | Observations | Periods | Days | Durations |
|---|---|---:|---:|---:|---:|
| short | Injected at 0.00617 d | 300 | 1,095,001 | 0.004–0.01 | 8 |
| long | Injected at 0.03457 d | 300 | 6,570,001 | 0.01–0.1 | 13 |
| j1637 | ZTF J1637+4917, Table 1 | 837 | 6,535,967 | 0.01–0.1 | 13 |

The two injected signals use seed 421, a common 365-day cadence and noise
draws. They are strong positive controls. The target uses the first year
of the [frozen public observations](../keller-bls/j1637.csv), with the
[original retrieval and preparation](../keller-bls/README.md#inputs-and-assumptions).
The actual baseline is about 363.109 days. Evaluate one likelihood grid
with oversample 10. Select the first maximum in increasing frequency.
The primary recovery rule is within **one frequency step** of the
injected or published period, evaluated in frequency. Record all exact
ties, their offsets and transit-mask digests. A second tied maximum
does not rescue a first-maximum miss. These targets were previously
examined and cannot establish detection completeness.

## Reproduce with uv

Use a clean checkout of the measured revision and a new output path for
each case. The driver installs locked dependencies, builds a release
wheel, checks installed source and binary bytes, and pins the parent
and every child to the first allowed logical CPU. Allow several hours
for the long grids. From the repository root on Linux x86-64, run

```sh
folder=$(mktemp -d)
for case in smoke short long j1637; do
    bash docs/benchmarks/eclipse_grid/measure.sh "$folder/$case" "$case"
done
```

The six-day smoke input exercises a 100,000-period boundary and a short
tail. Its one unscored round is excluded from all results. The
[hosted comparison](../../../.github/workflows/eclipse-grid.yml) runs
the three full cases on independent hosts. Never pool their clocks.

## Matched controls and outcomes

Each case runs four configurations, each in a fresh process. Original
and control never import Rastropy. Rust and repeat import the same
release extension and enable the original Astropy call using
`accelerate_transit_search(workers=1)`. Each must report one accepted
search, zero declines and successful restoration. Fix the numerical
thread counts at one. Log the host, version, binary, upstream modules,
package sources and input identities. Use one full unscored round,
followed by eight complete matched rounds. The two balanced four-round
blocks use the [schedule](../development275/schedule.py) with seed
2752026. Every configuration occupies each position once per block,
and each distinct ordered pair occurs once across adjacent positions.

The clock starts just before the scope. It includes the full
`BoxLeastSquares.power` call, maximum selection, the winning transit
mask and scope exit. Imports, grid creation, model construction,
downloads, hashing and tie analysis are outside. Record elapsed time
and process CPU time in ns. Sample peak resident memory in KiB before
validating the outputs. It includes interpreter and input setup.

The [worker](worker.py) checks pre/post model and argument contents,
layout and model attribute identities. Verify objective, every array
including the period grid, strides, owner type, flags, dtype, hashes of
all bytes, non-aliasing, all selected indices, masks, signal recovery,
no warnings and restoration of bindings. All 36 visits must agree within
a case. The [original observation](../keller-bls/README.md#cost-of-a-single-search)
fixes the input hash, grid, first maximum, winning mask and recovery
decision. Report any differences in other field bytes across hosts
separately. The clock and control process never use a cached search
result. Failed visits stop that case and retain a journal. Discard no
timed observation and perform no automatic timing retry.

## Estimation specified before the hosted runs

- The primary ratios use stock time divided by Rust time in the same
  round. Report medians and the median paired difference in seconds,
  with 95% intervals from 10,000 resamples of whole rounds using NumPy
  `default_rng(3802026)` and linear percentiles. Repeat independently
  for elapsed and CPU time. Record peak memory by configuration.
- Require both stock/control and Rust/repeat ratio intervals on the
  corresponding clock to fall inside 0.95–1.05 before claiming a speed
  gain. Require a median above 1.05 and a lower endpoint above 1.
  A slowdown requires a median below 0.95 and upper endpoint below 1.
  For 100× require a lower endpoint of at least 100. Withhold unstable
  comparisons regardless of apparent gain. Show every raw visit.
- The original one-off runs are excluded. The intervals describe
  repeatability conditional on this grid and host. They do not capture
  variation across sources, alternatives to BLS, choice of period grid
  or survey selection. These are targeted scientific checks and add no
  projects to the [workflow sample](../../workflow-timings.md).
