# Does a faster ARM64 search find the same eclipse?

On a Linux ARM64 runner, finding the peak for **J1637+4917** took
**202.76 CPU seconds** with Astropy, **186.50** with the earlier
Rastropy preview and **50.15** with the ARM NEON build. All three
returned the same two tied peaks and marked the same 15 observations.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="Median CPU seconds for Astropy, the earlier Rastropy preview and the NEON build. Linux ARM64 took 202.76, 186.50 and 50.15 seconds. Apple Silicon took 135.67, 128.97 and 28.30 seconds. The Apple NEON repeats were unstable.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/arm_bls/compare.html)
and open it locally to switch clocks and inspect individual rounds.
[Read the measurements](REPORT.md) · [Get the times](visits.csv) ·
[Check the intervals and repeat tests](estimates.csv)

The new build ran **4.04× faster than Astropy** and **3.72× faster
than the earlier preview** on Linux ARM64. Its median peak memory
rose from 520 MiB with Astropy to 582 MiB. On an Apple M1 virtual
machine, the upper limit of the new build's repeat interval was 1.09,
above the 1.05 limit in the [plan](METHOD.md). We withhold both
speedups involving that build on the M1.

## What changes in Python?

Use the same `BoxLeastSquares` model, 6,535,967 trial periods and 13
durations in both cases. Build the model from the 837
[ZTF measurements](../keller-bls/README.md) with unit weights.

```python
# Original Astropy
reference = model.power(periods, durations, method="fast", objective="likelihood")

# Either Rastropy build
import rastropy as rt

with rt.accelerate_transit_search(workers=1):
    result = model.power(periods, durations, method="fast", objective="likelihood")
```

The [earlier preview](../../releases/timeseries8-20261221-7e4200f/timeseries.txt)
scores windows individually on ARM64. The
[measured build](https://github.com/BowangLan/rastropy/tree/6d8a25ef2e84129b116ddec75e820c4e47de8886)
uses ARM vector instructions to skip windows that cannot improve
the best score. Uncertain windows still get the full calculation.
The [proof](PROOF.md) states the assumptions for that decision.

## What did we learn about the star?

The first maximum misses the published period by 1.222 frequency steps.
An equal maximum next to it misses by only 0.222 steps. Both use
exactly the same exposures. A one-step recovery rule based on the first
maximum therefore still records a miss. The faster code cannot resolve
this ambiguity. See [how we defined recovery](../eclipse_grid/METHOD.md).

## Check the evidence

All 84 visits used Astropy 8.0.3 on Python 3.12.16. The timer includes
scope entry, the search, peak selection and scope exit. The periods
and model were in memory. The two machines supplied separate comparisons.
Each also ran [generated differential tests](REPORT.md#differential-tests-before-timing)
for both objectives on Astropy 7 and 8. Those tests check agreement
on finite examples. They cannot establish equivalence for every input.

From a checkout with the measured commit in its history, run

```sh
uv run --locked python -m docs.benchmarks.arm_bls.charts --git --check
uv run --locked pytest -q tests/test_arm_bls_study.py tests/test_arm_bls_results.py
```

The first command verifies the pinned journals, recomputes the paired
statistics and compares the generated files byte for byte. Omit `--git`
to check the archived records without source history. To repeat the
experiment on native hosts, see the [workflow](../../../.github/workflows/arm-bls.yml)
and the [schedule and measurement rules](METHOD.md).
