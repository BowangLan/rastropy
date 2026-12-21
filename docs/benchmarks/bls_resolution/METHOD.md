# Can the same time buy a fourfold finer search?

This follow-up uses a published grid and all
[33 known binaries](../keller_sample/METHOD.md). We have already
seen the [original fits and timings](../bls_screen/REPORT.md), including
the five direct period matches, the four other ties in Table 1 and
the effect of changing frequency precision. We also know the total
numbers of rows returned in the 33 IRSA downloads. We specify this
comparison before measuring the extra frequencies or evaluating
these predictions on the later observations. It is an exploratory
follow-up on the same small sample.

[Keller et al. (2022), section 3.1](https://arxiv.org/abs/2105.14028)
supply the frequency rule. A motivation for testing resolution comes
from the [TESS Quick-Look Pipeline study by Kunimoto et al. (2023)](https://iopscience.iop.org/article/10.3847/2515-5172/acbc13).
They tried a different search on different hardware with different
constraints. Here we change only the density of trial frequencies
for a stellar binary search. We make no comparison of CPU and GPU
speeds and no assumption that denser sampling improves recovery.

## Fix the trials

Use the archived [20,879 ZTF observations](../keller_sample/epochs.csv),
all initial and final cuts for information and both original period
ranges for **every** source. Retain equal weights, median alignment
to r, negated magnitudes, the first HJD origin, fast likelihood,
oversampling of ten and the identical 8 and 13 duration choices.
There is no refit around a published period.

For each band let `a` and `b` be the lower and upper periods, `T` the
observation span and `d = 0.0005 / (b T)` the original frequency step.
For factor `q` in {1, 2, 4}, evaluate increasing frequencies
`1/b + (j/q) d` for integers `0 ≤ j ≤ floor(q (b/a − 1) T / 0.0005)`.
Use the exact expression order of the [original generator](../../../benchmarks/keller_bls.py)
for the original step and number of trials, and cap the final frequency
at `1/a`. Invert to periods in binary64. Derive the finer frequencies
directly from the index, without rounding or interpolating a score.

| Density | Short band | Long band | Total per full search |
|---|---:|---:|---:|
| Original | 61,278,615 | 367,671,600 | 428,950,215 |
| Twice | 122,557,212 | 735,343,180 | 857,900,392 |
| Four times | 245,114,405 | 1,470,686,339 | 1,715,800,744 |

Allocate one quarter of the finest grid at a time. The four calls
per band use finest indices `4i+r` for each remainder `r=0,1,2,3`.
The original uses 0, twice uses 0 and 2, fourfold uses all. Require
the r=0 inputs, state, hashes, layouts, results and ties to agree with
the earlier Astropy run. Subsets for the middle density are extracted
from these calls and have no independent timing.

Every period uses the same model and duration choices. The maximum
over a union is the maximum of the separate maxima. When powers tie,
take the short band before the long, then the smallest **interleaved**
index. Never take a later trial merely because it was computed earlier.
Sorted union of the tied maxima from the maximizing subsets recovers all
maxima. These are exact statements for a given array of comparable powers
and identical per-period scores. Check the split against single-call
Astropy on small cases and compare all full results against Astropy on
the identical input subsets. Bitwise equality between separate runs and
any unexecuted monolithic 45-million-element call is an assumption.

## Outcomes

1. **Primary science comparison.** Compare the count of first peaks
   within one **original** frequency step of the published frequency
   at fourfold versus original density among the 15 in-range systems
   in Keller Table 1. Use absolute frequency error, the step of the
   winning band and the table values as printed. Keep the same tolerance
   on both grids. Show every gain and loss, and the twice-density
   intermediate. Also report a stricter one-step test using each grid's
   own step, the closest equally high peak and all 33 classifications
   using the [pre-existing reference choices](../keller_sample/REPORT.md).
   Report changes in the winning mask even at equal power. A tie
   containing a match does not promote the first peak. Timing success
   does not change the scientific criterion.
2. **Later photometry.** Extract measurements with `58849 ≤ MJD < 60310`,
   programs 1–3, g/r/i, catalog flags below 32768, from the same 33
   [frozen IRSA responses](../keller_sample/provenance.json). Verify the
   raw SHA-256 digests and reproduce the early file before extraction.
   Keep unique exposures, finite times and magnitudes, positive errors,
   r coverage and at least ten observations. Exclude every exposure in
   a duplicate or nonmonotonic time group and record counts. Count a
   missing or ineligible series as unsupported. Align the later band
   medians to the later r median independently. Retain the discovery
   time origin. Use the first period, phase and duration unchanged.
   For each of the 99 predictions, apply the [rank test](../eclipse_selection/METHOD.md#fixed-phase-in-later-observations),
   with tail threshold `0.05 / (3 × 33)`. The stricter threshold here
   counts all three densities. Require five points inside and outside,
   positive centered rank sum and `0 < duration < period`. Give the
   count of supported predictions before selection, the number also
   passing the post-search cuts and the number also matching a label.
   Keep all declines. Do not optimize on these later data. This is a
   test of an out-of-sample prediction. It assumes a uniform relative
   phase under the null. Shared aliases, cadence, flux limits, timing
   changes and source selection can all affect it. Many labels come
   from these binaries' extensive observational histories. Neither
   independence from the published labels nor a false-alarm rate in
   a survey is established.
3. **Compute budget.** Subtract the CPU time to search the entire fine
   grid with the [public Rastropy wheel](../../wheels.md) from stock
   Astropy at original density. Report the signed minutes left, the
   independent repeat, elapsed totals and peak process RSS. These are
   different amounts of work. Do not report their ratio as a speedup.
   The [equal-work comparison](../bls_screen/README.md) is separate.

## Execution and qualification

Eleven partitions each contain three systems with the same target
index modulo 11. Use one logical CPU per runner. Each star has two
visits to each timed method, in a shuffled four-arm Williams square
with seed 3942026. Use eight full squares and the first row of a ninth
in catalog order. Each visit starts a new process. The two stock
visits cover the original frequencies and the two Rust visits cover
all four subsets. After these four visits, make a fifth Astropy visit
to verify every additional frequency once. It does not contribute to
either budget. Stock processes must never import Rastropy.

Include opening and reading the local CSV, initial cuts, model and
period generation, scope entry and exit when used, complete fits,
first mask, candidate and winner selection. Sum the measured stages.
Exclude startup, imports, extra state checks and hashing, later
validation, label checks and downloads. Include the cost of any
delegation. Peak RSS includes checks. Keep clocks in nanoseconds.
Record process and binary identity. Use CPython 3.12.16, Astropy
7.2.4, NumPy 2.5.5 and the pinned Linux x86-64 wheel. The rehearsal
rescales the first source to six days and has no scientific use.

Check every visit, both bands, input and model state, binding restoration,
all eight arrays including the periods, memory independence and layout,
every maximum index and its mask, selection and active route. Apply the
[original no-fit rule](../eclipse_selection/completion/README.md) per
public call, preserving every index and all defined values. A warning,
unexpected route, output mismatch, invalid input or environment change
invalidates the visit. Retain partial journals. Do not drop a failed
target, pool different attempts or select visits by time.

Sum times over all 33 stars before differencing. Draw 10,000 paired
samples of 11 whole partitions of three with replacement, with NumPy
`default_rng(3942026)`, using the same sampled indices for all visits.
Use linear 2.5 and 97.5 percentiles. Require both primary/repeat
ratio intervals within [0.95, 1.05] on the clock in question. Otherwise
withhold the budget verdict. With stable repeats, call the fine search
affordable on this sample if the lower endpoint of time left exceeds
zero and the repeat fits too. Call it over budget if the upper endpoint
is negative and the repeat exceeds the budget too. Otherwise report
an inconclusive comparison. The intervals describe these partitions,
not new hardware, other stars or follow-up labor.

## Data and reproducibility

See the [original selection and credits](../keller_sample/METHOD.md).
The same restrictions on positional matches, source flags and current
photometry in historical date ranges apply here. All 33 coordinates
are known. The grid search receives no period labels. Success on this
sample cannot estimate discoveries or completeness among unknown stars.
