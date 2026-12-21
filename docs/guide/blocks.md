# Bayesian Blocks for light curves and flare searches

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Fitting measurements](#fitting-measurements)
- [Try Bayesian Blocks](#try-bayesian-blocks)
- [How fast is Bayesian Blocks?](#how-fast-is-bayesian-blocks)
- [Survey results and observing gaps](#survey-results-and-observing-gaps)
- [How fast is the whole infrared search?](#how-fast-is-the-whole-infrared-search)
- [How often did the search flag nearby sources?](#how-often-did-the-search-flag-nearby-sources)
- [Would WISE have seen a flare between visits?](#would-wise-have-seen-a-flare-between-visits)
- [Can a WISE alert use only earlier visits?](#can-a-wise-alert-use-only-earlier-visits)
- [What does batching the WISE review save?](#what-does-batching-the-wise-review-save)
- [How long does a single million-point fit take?](#how-long-does-a-single-million-point-fit-take)
- [What about millions of short light curves?](#what-about-millions-of-short-light-curves)

## Fitting measurements

### Try Bayesian Blocks

This small example finds the start and end of a dip. The direct
Rastropy import works without changing any Astropy bindings.

```python
import numpy as np
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
import rastropy as rt

time = np.arange(120, dtype=float)
flux = np.repeat([1.0, 0.98, 1.0], 40)

# Original Astropy
original = bayesian_blocks(time, flux, 0.003, fitness="measures")

# Rastropy, with the same inputs and uncertainty
with rt.capture_dispatch(details=True) as calls:
    fast = fast_blocks(time, flux, 0.003, fitness="measures")

np.testing.assert_array_equal(fast, original)
print(fast.tolist())  # [0.0, 39.5, 79.5, 119.0]
for (operation, backend, reason), count in calls.items():
    print(operation, backend, reason, count)
```

On the measured setup this prints `stats.bayesian_blocks rust measures 1`.
If you see `astropy`, the next field explains why. An existing script can
use `--scope bayesian-blocks --explain` to
[check the same decisions](../scripts.md#why-did-astropy-handle-this-call).

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/bayesian_blocks.py)
evaluates every possible start for the next interval.
[Rastropy](../../rust/src/measure_blocks.rs) skips starts that cannot improve
the fit, allowing for rounding. The [Kepler benchmark](../benchmarks/development294/README.md)
also accelerates FITS column access. To keep your original import, use
`with rt.accelerate_bayesian_blocks():` around the Astropy call.
For Gaussian measurements, Rust can now handle as few as **two visits**.
For photon arrivals it still needs at least 32 distinct times.
[Conditions and fallbacks](../robust-statistics.md#flux-measurements-with-uncertainties) ·
[Kepler script](../../examples/kepler_blocks.py)

### How fast is Bayesian Blocks?

On **observed Kepler data**, a quarter of Kepler-69 took 264 ms with
Astropy and 7.30 ms with Rastropy (36.16×). The GJ 1243 flare search
went from 30.46 s to 138 ms (223.03×). Both implementations returned
the same 5,974 candidates. Of 6,107 catalog flares, 4,527 overlapped a
candidate by at least two samples. Those counts depend on the detector.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/gaussian_pruning/cost-mobile.svg">
  <img src="../benchmarks/gaussian_pruning/cost.svg" alt="Complete Gaussian Bayesian Blocks jobs on one CPU. With observed Kepler data, 15.05× to 36.60× for one quarter and 223.03× for a flare search. Simulations ranged from 227.16× for ten quiet short series to 979.13× for one quiet long series.">
</picture>

The biggest gain came on a **simulation**. For 50,000 observations
of a constant source with noise, the new solver took 13.52 ms, down
from 2.04 s with the earlier Rust solver and 13.20 s with Astropy.
All three kept a single interval. After injecting a dip, all three
found the start exactly and placed the end eight observations late.

[Compare the two Rust solvers and Astropy](../benchmarks/gaussian_pruning/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/gaussian_pruning/compare.html) ·
[See the original sparse simulation](../benchmarks/variability/README.md)

## Survey results and observing gaps

### How fast is the whole infrared search?

Changing one import in a search of **317,755 real WISE exposures**
made the Bayesian Blocks fits **80.48× faster**. Reading the FITS file,
preparing visits, finding flares and writing the CSV brought the
whole-job gain to **4.42×**. Keeping the original import and putting
the loop inside `rt.accelerate_bayesian_blocks()` also gave 4.42×.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_survey/speed-mobile.svg">
  <img src="../benchmarks/infrared_survey/speed.svg" alt="Astropy vs. Rastropy on 823 known infrared flare hosts. Complete job from FITS to CSV fell from 920 to 208 milliseconds. Fitting both bands went from 722 to 8.95 milliseconds.">
</picture>

Both wrote identical candidate files. **225 of 823 hosts** matched
a published peak within 90 days. Shuffling the same visits gave
a median of 10 matches. These were known flare hosts, so the
experiment cannot measure a survey false alarm rate.

[Compare the code, data and recovery by visit count](../benchmarks/infrared_survey/README.md) ·
[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_survey/compare.html) ·
[Check why another CPU can change the CSV](../benchmarks/infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)

### How often did the search flag nearby sources?

We paired 582 of those hosts with nearby sources of similar catalog
brightness, color and uncertainty. On **439,871 exposures**, the
full search took **1.73 CPU seconds with Astropy and 404 ms with
Rastropy**. Both flagged the same 116 hosts and no nearby sources.
Only 278 nearby sources had enough visits to fit. Their true
variability is unknown.

<details>
<summary>Compare the times, coverage and recovery of injected flares</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_controls/comparison-mobile.svg">
  <img src="../benchmarks/infrared_controls/comparison.svg" alt="The full FITS-to-CSV search was 4.29 times faster with Rastropy. The Bayesian Blocks fits alone were 80.10 times faster.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_controls/coverage-mobile.svg">
  <img src="../benchmarks/infrared_controls/coverage.svg" alt="Of 582 pairs, 565 hosts and 278 comparison sources retained at least two usable visits.">
</picture>

On the 241 comparison curves with at least four visits, we brightened
two consecutive visits in both bands. Both methods recovered **4 of
241** events at four times the median error and **141 of 241** at
eight times. Zero unaltered flags cannot establish a false-positive
rate without labels.

</details>

[See the observations and timing intervals](../benchmarks/infrared_controls/README.md) ·
[Download the interactive matched light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_controls/compare.html)

### Would WISE have seen a flare between visits?

We moved simulated flares through the observing gaps of all 582
field sources. For a 50% brightening lasting 365 days, the search
recovered **17.34% of possible start dates**. At 180 days it
recovered **0.71%**. A one-year flare had enough observations
for our test only 20.48% of the time.

The [95,490 fits](../benchmarks/infrared_cadence/README.md) took
**86.48 CPU seconds with Astropy and 733 ms with Rastropy**.
Creating signals, fitting and scoring the results on prepared visits
took **91.88 and 6.12 seconds** respectively. Both programs placed
the same 567,479 boundaries.

<details>
<summary>Compare the 117.48× fitting gain with 14.98× for the experiment</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_cadence/timing-mobile.svg">
  <img src="../benchmarks/infrared_cadence/timing.svg" alt="Median CPU time on prepared WISE visits. The paired speedup was 117.48× for Bayesian Blocks and 14.98× including pulse generation and recovery checks.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_cadence/calendar-mobile.svg">
  <img src="../benchmarks/infrared_cadence/calendar.svg" alt="No 30- or 90-day pulse covered enough visits. Recovery rose from 0.71% at 180 days to 22.06% at 730 days.">
</picture>

The [interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_cadence/compare.html)
lets you change the start date, duration and brightness. Save the file
and open it locally. These are artificial signals on measured dates.

</details>

**What if only one visit caught the flare?** A separate
[review list](../benchmarks/infrared_alerts/README.md) kept the
original candidates and recovered **9.57%** of all 90-day starts,
up from zero. Astropy and Rastropy agreed on all 57,154 fits.
The [single-visit experiment](../benchmarks/infrared_alerts/TIMING.md)
took **50.66 CPU seconds with Astropy and 3.28 with Rastropy**,
including selection and recovery counts.

**What if the review code changes too?** In a [separate comparison](../benchmarks/wise_batch/README.md)
with both solvers using the same batched review, 57,154 fits and the
recovery counts took **48.86 CPU seconds with Astropy and 1.36 with
Rastropy**. That’s **35.71× faster**. On 823 observed hosts, including
reading the FITS data and writing the candidates, the gain was **5.70×**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/wise_batch/comparison-mobile.svg">
  <img src="../benchmarks/wise_batch/comparison.svg" alt="Switching just the Bayesian Blocks solver in the WISE file search took it from 1,739 to 367 ms with original review, or 1,663 to 292 ms with batched review. The injection experiment went from 50.47 to 3.34 seconds or 48.86 to 1.36 seconds respectively.">
</picture>

[Compare one change at a time](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_batch/compare.html)
by saving the chart and opening it locally.

<details>
<summary>Compare both rules and inspect 16 additional alerts on real hosts</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_alerts/timing-mobile.svg">
  <img src="../benchmarks/infrared_alerts/timing.svg" alt="The WISE single-visit experiment ran 15.49 times faster. Bayesian Blocks alone ran 114.96 times faster.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/infrared_alerts/recovery-mobile.svg">
  <img src="../benchmarks/infrared_alerts/recovery.svg" alt="With a 50 percent brightening in both bands, reviewing single visits raised recovery for simulated 180-day events from 0.71% to 18.38%.">
</picture>

For a 90-day flare only 12.79% of starts had a visit inside and another
outside. The extra review found 74.81% of those. On unmodified data,
15 of the 16 additional host alerts fell within 90 days of the catalog
date. These dates come from related observations.
When we [split the exposures](../benchmarks/wise_split/README.md)
between two light curves, only **5 of 16** alerts picked the original
visit in both halves.

[Explore the dates and one-band controls](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_alerts/compare.html)
or [run the example on 317,755 exposures](../benchmarks/infrared_alerts/README.md#compare-the-methods-on-your-machine).

</details>

### Can a WISE alert use only earlier visits?

The [past-only replay](../benchmarks/wise_history/README.md)
checks a new measurement against earlier visits in both infrared bands.
Changing one import took it from **13.96 to 0.984 CPU seconds**
(14.32×), with the same 8,989 decisions. Keeping the Astropy import
and entering one Rastropy scope took 1.003 seconds.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/wise_history/timing-mobile.svg">
  <img src="../benchmarks/wise_history/timing.svg" alt="WISE alert replay. The direct import accelerated fitting 69.93 times and the whole replay 14.32 times. Using a scope gave 62.23 and 13.99 times.">
</picture>

[Explore the alerts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_history/compare.html)
offline. Compared with treating the whole history as one group,
Bayesian Blocks flagged **922 more visits** on 582 catalog hosts.
Only five more hosts had their first alert near the catalog date.
The choice of baseline changes that result. Switching solvers preserves it.

**How many alerts need review?** Reporting the start of each bright
episode and significant rises reduced [1,180 reports to 351](../benchmarks/wise_notice/README.md).
Hosts with a report near the catalog date fell from 203 to 140.
[Inspect the visits](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_notice/compare.html)
to see where the rule skipped a peak. This step comes after the timed search.

### What does batching the WISE review save?

With batched review, changing **only the fitting import** reduced
the time for 8,989 decisions from **9.113 CPU seconds to 0.364 seconds**
(25.43×). Every program wrote the same 1,181 alerts on 237 sources.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/wise_prefixes/comparison-mobile.svg">
  <img src="../benchmarks/wise_prefixes/comparison.svg" alt="Astropy versus Rastropy on the same 8,989 WISE decisions. Individual review took 9.434 versus 0.654 CPU seconds. Batched review took 9.113 versus 0.364 CPU seconds. The paired speedups were 14.44× and 25.43×.">
</picture>

Holding the fitting library fixed and batching the Python review
sped up the full Rastropy replay by **1.80×**. The same change with
Astropy missed the 5% threshold. The fits still took about nine
seconds. All four programs were timed together on a different
machine from the earlier study.

[Compare the code and CSV files](../benchmarks/wise_prefixes/README.md) ·
[See the timing for each step](../benchmarks/wise_prefixes/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_prefixes/compare.html)

### How long does a single million-point fit take?

We simulated one noisy star with a dip lasting 180 observations.
Generating, fitting and checking the million-point curve took a median
**4 h 32 min of CPU time in Astropy**, **911 ms with a direct Rastropy
import** and **654 ms with the Astropy call inside a Rastropy scope**.
Every call found the same dip, missing the first and last dimmed points.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/long_curve/comparison-mobile.svg">
  <img src="../benchmarks/long_curve/comparison.svg" alt="Median CPU times at 100,000 observations were 98.5 s for Astropy, 57.2 ms for the direct import and 62.2 ms for the scope. At one million they were 4 h 32 min, 911 ms and 654 ms. The repeat timings varied by more than 5%.">
</picture>

**Why no multiplier?** Across three rounds on the development machine,
Astropy ranged from 4 h 20 min to 5 h 49 min. The direct import ranged
from 686 ms to 1.49 s. All three methods exceeded the 5% timing spread
allowed by the [comparison plan](../benchmarks/long_curve/METHOD.md).
The measurements describe one simulated star at each size.

[Compare the two Python calls](../benchmarks/long_curve/README.md) ·
[See every round](../benchmarks/long_curve/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/long_curve/compare.html)

### What about millions of short light curves?

Screening **two million simulated sources** took **17 min 56 s with
Astropy and 10.04 s with Rastropy** (107.35×). Both returned the
same 7,338,268 boundaries and flagged the same 1,537 of 500,000
noise-only sources. The times cover fitting and detection on
prepared arrays. One NEOWISE galaxy supplied the cadence and errors.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/sparse_dispatch/screening-mobile.svg">
  <img src="../benchmarks/sparse_dispatch/screening.svg" alt="Astropy vs. Rastropy, screening 16,000, 200,000 and 2,000,000 simulated light curves. Paired speedups of 117.88×, 132.03× and 107.35×. Both recovered 41.2% of flashes, 83.1% of plateaus and 74.1% of dips at four times the median visit error.">
</picture>

At eight visits per source the gain was **60.83×**. At 22 visits it
was **141.41×**. With the same Rust solver, cheaper Python checks
reduced the combined time from 15.51 s to 10.04 s.
[Compare all three implementations](../benchmarks/sparse_dispatch/README.md)
or [download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/sparse_dispatch/compare.html)
to change the number of visits, clock or signal strength.
