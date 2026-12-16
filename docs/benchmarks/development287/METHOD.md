# CCD spatial median experiment

Use the [existing CCDProc guide and Palomar LFC observation](../development284/METHOD.md).
The input SHA-256, header checks, guide source range, random controls,
[reduction code](../../../benchmarks/ccd_reduction.py) and
[consumer lock](../development267/consumer/uv.lock) stay fixed.
Record all 31 guide statements, including both cosmic-ray removal methods.
This is the only project observation. The small guide uses a continuous
image and must take the earlier rank filter.

The three detector cuts retain the rightmost 32 overscan columns of
`ccd.043.0.fits` from [Zenodo](https://doi.org/10.5281/zenodo.3254683).
Reduce each using deviation estimation, 1.1 electron/ADU gain, 11 × 11
cosmic-ray cleaning, overscan removal and trimming. Separately call
CCDProc's public `median_filter` on the original uncorrected ADU data
in a CCDData object. The 11 × 11 call measures the footprint in the
reduction. The 15 × 15 call exercises the largest supported window and
unsigned counts above 127. These overlapping cuts and individual methods
have no additional weight in the ten-project assessment.

| Cut | Shape | Pixels | Exact window selections at 11 / 15 | Paired rounds |
|---|---|---:|---:|---:|
| Medium | 512 × 544 | 278,528 | 792 / 741 | 16 |
| Large | 1536 × 1568 | 2,408,448 | 3,986 / 3,329 | 12 |
| Super | 4128 × 2080 | 8,586,240 | 30,529 / 28,203 | 8 |

The last count pair per cut is a dispatch expectation from local runs.
The gain-corrected 11 × 11 input happens to yield the same counts as
the raw frame. The Rust kernel has no knowledge of these data or counts.
The workers require the expected route and compare the results with stock
on each invocation. Correctness and timing have different tests.

## Protocol

* For each size run four long-lived interpreters on one logical CPU with
  single-thread numerical libraries. Use the [earlier balanced schedule](../development275/schedule.py).
  Only one process performs work at any time. Two independent processes
  use unmodified Astropy, SciPy and CCDProc without importing Rastropy.
  Build two release wheels with uv, Python 3.12.16, the same locked Rust
  dependencies and the same compiler. Both use `accelerate_ccdproc()`
  and `accelerate_uncertainties()`. Previous is `a652d3306e416748dc41821b02c20bf025d2ce24`.
* Warm up each process once. The guide uses 32 measured rounds of three
  calls per visit. Each detector visit has one reduction followed by
  the two median calls in increasing size. Measure wall and process CPU
  time from scope entry through scope exit. Include reduction observer
  copies for consistency with earlier work. Exclude isolated filter
  observation, input setup and downloads, imports, compilation, explicit
  collection, heap trimming and validation. Report cumulative RSS through
  the observers. It includes setup and earlier runs in that worker.
* Compare every call including warmup with the first stock observations.
  Match every serialized named array and state record and warning type
  and text. Check restoration, input snapshots, array layout and
  independent ownership on isolated calls. The reduction observer
  preserves the [prior limitations](../development284/PROOF.md).
  Hardware differences can change guide digests across hosts.
* Take the arithmetic mean per batch and median within-round time ratios.
  Use the [prior analysis](../development284/analysis.py) with NumPy
  default_rng seed 2842026, 10,000 resamples of whole rounds and percentile
  limits 2.5 and 97.5. Require the stock/control interval inside [0.95, 1.05]
  before a speed verdict. A gain requires median above 1.05 and lower
  limit above 1. Regression requires median below 0.95 and upper limit
  below 1. Other cases are inconclusive. Only a controlled lower limit
  of at least 100 for the guide qualifies for the target. No outlier
  removal. Intervals assume exchangeable rounds on one host. They omit
  multiple testing, environmental and population variation.

## Repeat

Use an AVX2-capable Linux x86-64 host with uv, Rust, curl, unzip, a C
compiler and a full Git clone at the measured revision. Set `LFC_FRAME`
to a previously downloaded and extracted FITS file to skip the download.

```sh
out=$(mktemp -d)
for tier in guide medium large super
do
    bash docs/benchmarks/development287/measure.sh "$out" "$tier"
done
```
