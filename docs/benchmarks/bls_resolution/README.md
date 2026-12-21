# Can more trial frequencies improve an eclipse search?

**Four times the frequency density fit the original CPU budget.
It recovered fewer published periods.** Searching the same 33 binaries
took 209.53 CPU minutes with Astropy on the original grid and 73.99
with Rastropy on the fourfold grid. Both implementations returned
the same fits on every common trial.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="The denser search left 135.54 CPU minutes. Among 15 systems, the first peak matched 5 published periods on the original grid, 5 on the twice-dense grid and 3 on the fourfold grid.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_resolution/compare.html)
· [Read all results](REPORT.md) · [99 predictions](predictions.csv)
· [165 process visits](visits.csv) · [Study plan](METHOD.md)

Open the downloaded HTML locally to switch grids, examine observations
near each eclipse and compare both clocks. The bars show **different
amounts of work**. For the same workload on both sides, see the
[original-grid speed comparison](../bls_screen/README.md).

## Why did the count fall?

We kept all original trial periods and filled the gaps in frequency.
For each grid we used the first maximum and the same tolerance of one
**original** step. Neither the published period nor later photometry
helped pick the winner. Of 15 systems in the search range, two kept
a direct match on the fourfold grid, one gained a match and three
lost one.

| Binary | Original distance | Fourfold distance | What changed |
|---|---:|---:|---|
| J1844+4857 | 4.740 steps | 0.760 | A higher peak included ten observations instead of nine and gained a match. |
| J1637+4917 | 0.191 | 1.941 | A higher peak included twelve observations instead of eleven and lost the match. |
| J1758+7642 | 0.761 | 1.011 | The first of five equal maxima moved outside tolerance. The eclipse mask stayed the same. |
| J1724+6044 | 0.605 | 1.355 | The first of four equal maxima moved outside tolerance. The eclipse mask stayed the same. |

Counting any equally strong peak gives **9 of 15 on both grids**,
with a different set of stars. Across all 33 systems the first period
changed for 25, and the winning eclipse mask changed for 13. The
[earlier J1637 experiment](../keller-bls/README.md) used a shorter
window of 837 observations. This sample has 897 for that star.

## Did the fitted periods predict later dimming?

None of the 99 predictions passed the [phase test](#test-a-prediction-in-later-observations)
on 36,017 separate detections from 2020–23. The observing dates and
fitted widths alone made a pass impossible for 67 of them, even
with perfectly separated bright and dim observations. The other
32 could have passed for some assignment of magnitudes. These
results cannot rule out an eclipse.

<picture>
  <source media="(max-width: 640px)" srcset="limits-mobile.svg">
  <img src="limits.svg" alt="The phase test could have passed for 10 original, 11 twice-dense and 11 fourfold windows. None passed on the real observations.">
</picture>

[Why the observing dates matter](../PHASE.md) · [Example](../../../examples/ztf_resolution.py)
· [Checks against a single Astropy call](../../../tests/test_bls_resolution.py)

## Estimate the job size

In a [uv checkout](../../../README.md#install-with-uv), the planning
command counts the trial periods without allocating the result arrays.

```sh
input=docs/benchmarks/keller_sample/epochs.csv
uv run --locked --no-sync python -m examples.ztf_resolution "$input" J1637+4917 --density 4 --plan
```

For the 897 measurements of J1637+4917 this gives 7,280,041 short
and 43,680,245 long periods. Use `--rust` instead of `--plan` for
the complete search, or omit both for Astropy. Even one source can
take many minutes and over a gigabyte of memory. Use `--density 1`
for the original grid or `--density 2` for intermediate resolution.

The code uses up to four calls per band. Each evaluates every fourth
frequency on the finest grid. Only one subset needs to be in memory
at a time. A tie between calls must select the earliest frequency
in the original ordering. `frequency_index` is the winning position
on the requested grid, starting at zero in the winning band.

## Repeat the experiment

The [driver](run.py) uses the published Linux x86-64 wheel, CPython
3.12.16 and one logical CPU. Each of eleven partitions contains three
systems. A practice run uses an artificial time span and cannot
supply a scientific result. Use a clean checkout at the measurement
revision, and new directories for each partition.

```sh
out=$(mktemp -d)
bash docs/benchmarks/bls_resolution/measure.sh "$out/test" practice
bash docs/benchmarks/bls_resolution/measure.sh "$out/part0" 0
```

Repeat with partitions 1 through 10 to cover every star. The
[plan](METHOD.md) distinguishes period recovery, independent later
photometry and the time left after buying the extra trials. All
three need a complete set of checked measurements.

### Check the original run

With the repository's Git history and locked uv environment, rebuild
the grids, repeat the peak checks, and compare each table, chart and
interactive view with the committed version.

```sh
uv run --locked python -m docs.benchmarks.bls_resolution.charts --git --grids --check
```

The 33 archived records cover 264 grid subsets, all 499 subset
maxima and 1,715,800,744 distinct trial positions. Every Rust call
used the native path. The extra Astropy visits cover all added
frequencies and contribute to neither budget. The intermediate grid
reuses a subset of those fits and has no independent timing.

The [measurement code](https://github.com/BowangLan/rastropy/tree/fc051676874638669e4c0e48df51dcc29111845a)
uses the wheel made at
[b6811fd](https://github.com/BowangLan/rastropy/tree/b6811fd329935f35aeb3ea7221e571f1f678d418).
The recorded manifest covers the same 384 files as the rehearsal.
It reused a source list that predated the addition of the
[ARM floating-point check](../../../rust/src/timeseries_fp.rs).
The [verifier](verify.py) checks that file separately, reconstructs
the original digest and compares **all** package Python, Rust, Cargo
and build files between the two commits. The downloaded wheel and
installed native library have separate SHA-256 checks.

The verifier can construct the trial arrays independently from
integer indices on the finest grid. It checks the recorded hashes,
model state and duration choices, then runs Astropy again at every
tied maximum and any recorded no-fit trial. Rechecking these points
does not establish that no other maximum exists. The full original
calls and the paired array comparisons address that question.

## Test a prediction in later observations

The [frozen CSV](later.csv.xz) contains 36,017 detections with
`58849 ≤ MJD < 60310`. All 33 systems have r-band coverage and
51–2,819 measurements each. Of the 36,017 observations, 17,321
are in r, 14,733 in g and 3,963 in i. We retain 817 with nonzero
catalog flags below 32768. No observation in this window failed
the remaining quality or uniqueness checks. The [selection counts](selection.json)
give the results for each star. See the [IRSA and ZTF credits](../keller_sample/METHOD.md#data-credit).

The [extractor](later.py) first reproduced the 20,879 discovery
measurements and all 33 SHA-256 fingerprints of the original
archives. Use the following command to verify the included extracts
offline. With the original raw responses, append `--compare DIR` to
repeat extraction as well. A newer IRSA release may differ even if
some observation dates remain the same.

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_resolution.later
```

We align the three later filter medians to the later r median. The
first discovery observation remains time zero. The period, phase
and duration come only from discovery. To pass the phase check,
the predicted dip must include at least five points, leave at least
five outside and have a positive sum of centered magnitude ranks.
The fraction of equally strong or stronger rotations may be at most
**1/1,980**. This uses all 99 predictions, including repeated
predictions. [Tests](../../../tests/test_resolution_holdout.py)
compare the rotation calculation with exact rational enumeration on
small examples, including ties and points on window edges. The
uniform relative phase assumption and other [limitations](METHOD.md#outcomes)
still apply.

The [analysis](analysis.py) merges ties in increasing frequency
order, counts a matching alternative peak separately and compares
the CPU budgets by subtracting totals. The [tests](../../../tests/test_bls_resolution_results.py)
exercise ties across calls, threshold equality, incomplete runner
groups and one-sided repeat failures. A separate [local-fit study](../eclipse_update/README.md)
uses the 2020–23 observations for fitting and reserves different
dates for evaluation.
