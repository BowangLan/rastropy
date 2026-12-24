# Eclipse searches with Astropy and Rastropy

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Box least squares on ZTF light curves](#box-least-squares-on-ztf-light-curves)
- [What changes in the search?](#what-changes-in-the-search)
- [How many eclipsing binaries can you search in 30 minutes?](#how-many-eclipsing-binaries-can-you-search-in-30-minutes)
- [What about depth signal-to-noise?](#what-about-depth-signal-to-noise)
- [Do more observations help?](#do-more-observations-help)
- [What if each measurement has an error bar?](#what-if-each-measurement-has-an-error-bar)
- [What if the winning dip is wider than half an orbit?](#what-if-the-winning-dip-is-wider-than-half-an-orbit)
- [What would searching more stars buy you?](#what-would-searching-more-stars-buy-you)
- [How much time does screening save?](#how-much-time-does-screening-save)
- [How much faster are different searches?](#how-much-faster-are-different-searches)
- [Does a faster fit find the same flares?](#does-a-faster-fit-find-the-same-flares)
- [Can it recover a published eclipse?](#can-it-recover-a-published-eclipse)
- [Transit predictions and observing windows](#transit-predictions-and-observing-windows)
- [Catalogs, exposure windows and transit predictions](#catalogs-exposure-windows-and-transit-predictions)
- [How fast is a transit search?](#how-fast-is-a-transit-search)
- [Exposure windows and transit predictions](#exposure-windows-and-transit-predictions)

## Box least squares on ZTF light curves

### What changes in the search?

Keep the Astropy `BoxLeastSquares` model, trial periods and durations.
The `with` block selects the Rust search and restores Astropy on exit.
Here is a smaller example with a simulated eclipse every 0.05 days.

```python
import numpy as np
from astropy.timeseries import BoxLeastSquares
import rastropy as rt

t = np.sort(np.random.default_rng(42).uniform(0, 365, 600))
model = BoxLeastSquares(t, np.where(t % 0.05 < 0.001, 0.8, 1.0))
periods, durations = np.linspace(0.04, 0.06, 1001), [0.001]

# Original Astropy
original = model.power(periods, durations, method="fast")

# Rastropy on one CPU
with rt.accelerate_transit_search(workers=1) as scope:
    fast = model.power(periods, durations, method="fast")

np.testing.assert_array_equal(fast.power, original.power)
print(fast.period[fast.power.argmax()], scope.accepted, scope.restored)
```

On the tested build, this prints `0.05 1 True`.
[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/methods.py)
prepares the inputs and builds the result in both cases.
[Rastropy](../transit-search.md) can skip repeated windows with the
same observations. [Run the full example](../../examples/keller_population.py)
or [see the code for 11 common calls](../../README.md#common-astropy-calls).

### How many eclipsing binaries can you search in 30 minutes?

We searched **33 known systems** across 428,950,215 trial periods
at the frequency spacing used by
[Keller et al.](https://arxiv.org/abs/2105.14028). Astropy and both
Rust builds returned the same periodograms, peaks and eclipse masks.
The full search took **197.86 CPU minutes with Astropy** and
**19.81 with Rastropy**, or **9.99× faster**. This saved 178 CPU
minutes compared with Astropy and 10½ minutes compared with the
previous Rust search.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/bls_screen/comparison-mobile.svg">
  <img src="../benchmarks/bls_screen/comparison.svg" alt="Astropy took 197.86 CPU minutes, the earlier Rust build 30.31 and Rastropy 19.81. In 30 CPU minutes the same order reached 4, 32 and 33 stars respectively. Both Rust builds reached all five period matches.">
</picture>

With **30 CPU minutes**, Astropy finished four stars and Rastropy
finished all 33 in the same order. Given time to finish, both
matched 5 of the 15 in-range periods in Keller's Table 1.
Four others had a matching tied peak. We took the first maximum
and counted a match if it fell within one frequency step.
These known systems cannot establish a discovery rate.

[Adjust the time budget](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_screen/compare.html)
or [explore all 33 folded light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/keller_sample/compare.html)
by saving either HTML file and opening it locally.
[See the paired measurements](../benchmarks/bls_screen/README.md),
including the increase in peak memory from 893 to 985 MiB.

<details>
<summary>Earlier results and the effect of the initial cuts</summary>

The [first study](../benchmarks/keller_sample/README.md) took
239.9 CPU minutes with Astropy and 31.4 with Rastropy, **7.65× faster**.
The chart below uses that study's computers and builds. The comparison
above ran both Rust implementations alongside Astropy on fresh hosts.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/keller_sample/budget-mobile.svg">
  <img src="../benchmarks/keller_sample/budget.svg" alt="In the earlier study one CPU hour reached eight stars and two matches with Astropy, all 33 and five matches with Rastropy.">
</picture>

The initial variability cuts would have excluded **J1724+6044**,
one of the five direct matches. Both studies searched all 33.

</details>

**Does numerical precision matter?** A separate [frequency rounding
experiment](../benchmarks/bls_precision/README.md) kept all 428,950,215
trials. Storing frequencies in 32 bits changed which observations fell
inside the eclipse for six stars. Both grids matched the same five
published periods. Rastropy keeps the periods you supply.

**What if we spend the saved time on a finer grid?** We kept all
428,950,215 original trials and searched 1,715,800,744 in total.
Rastropy finished the larger job in **73.99 CPU minutes**. Astropy
took **209.53** on the original grid. The first peak matched **3 of
15** published periods on the finer grid, down from **5 of 15**.
The two implementations agreed on every shared trial.

<details>
<summary>Compare grid sizes and see why two tied peaks changed the count</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/bls_resolution/comparison-mobile.svg">
  <img src="../benchmarks/bls_resolution/comparison.svg" alt="The fourfold search fit the original CPU budget. Direct matches fell from five to three. Nine systems on each grid had at least one matching maximum.">
</picture>

Two systems kept the same winning observations even as an earlier
equal peak moved outside tolerance. One other system lost a match
and another gained one. We report minutes for these different grids.
The speedups above compare identical work.

</details>

[See all 33 binaries](../benchmarks/bls_resolution/README.md) ·
[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_resolution/compare.html)

**Can the fitted periods predict later eclipses?** In a
[follow-up on 9,656 separate ZTF observations](../benchmarks/eclipse_update/README.md),
adding four years of photometry improved the dimming contrast on
22 of 33 stars. All three fits matched five published periods.
None of the 99 predictions passed the phase test. The
[observing dates and window widths](../benchmarks/PHASE.md)
made a pass impossible for 96 of them.

### What about depth signal-to-noise?

The timings above use Astropy's default `objective="likelihood"`.
With `objective="snr"` on both sides, the same 33 binaries took
**355.55 CPU minutes in Astropy and 19.04 in Rastropy**. That’s
**18.68× faster** on the measured Linux x86-64 build. The [timed
revision](https://github.com/BowangLan/rastropy/tree/755b9ec0f39d075112bafef047ff6d246664f161)
used the depth SNR optimization included in the current previews.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/bls_objective/timing-mobile.svg">
  <img src="../benchmarks/bls_objective/timing.svg" alt="Depth SNR on 428,950,215 periods. Astropy took 355.55 CPU minutes, earlier Rust 31.44 and Rastropy 19.04.">
</picture>

The objective changes the scientific answer. Switching from likelihood
to depth SNR recovered one additional published period, **6 of 15**
instead of **5 of 15**. Both libraries agreed for each objective.
The initial variability screen would have excluded the extra match.

<details>
<summary>See the two eclipse fits for J1513+7037</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/bls_objective/j1513-mobile.svg">
  <img src="../benchmarks/bls_objective/j1513.svg" alt="The likelihood fit covers 76 percent of a cycle and misses the period. Depth SNR covers 5.7 percent and recovers it.">
</picture>

The SNR objective refits every phase and duration. Sorting a likelihood
result by `depth_snr` can miss the best SNR window.

On [45,673 later observations](../benchmarks/score_forecast/README.md),
the SNR window selected fainter points more consistently for eight
stars, less consistently for four and equally often for 21. For
J1513+7037 the predicted dip stood out more clearly, but the observing
dates made a pass on the separate phase test impossible.

</details>

**Would SNR find more in a survey?** With eclipses injected at 64 Gaia
positions, SNR recovered **32** and likelihood **21**. SNR also passed
44 of the same 64 light curves after we shuffled their measurements,
against none for likelihood. A variability screen reduced that to
four and kept 29 of the 32 recoveries.
[See the trade-off](../benchmarks/bls_objective/README.md#does-snr-recover-more-eclipses-at-new-positions)

[Try both scores and check the build](../benchmarks/bls_objective/README.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_objective/compare.html)

### Do more observations help?

For seven known double white dwarfs, adding four years of ZTF data
raised published period matches from **1 to 3 of 7**. The other four
fits moved to exactly half the published period. Raising the longest
trial period from 0.1 to 0.2 days changed none of the answers.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/double_wd/recovery-mobile.svg">
  <img src="../benchmarks/double_wd/recovery.svg" alt="Through 2019 one first peak matched and two matched half the period. Through 2023 three matched and four matched half. Astropy took 383.7 CPU minutes for the largest search and Rastropy 27.2.">
</picture>

The largest search took **383.7 CPU minutes with Astropy and 27.2 with
Rastropy**, or **14.11× faster** (95% interval 12.10–16.70). Both
returned the same fits. Using the data through 2023, all seven
predicted eclipse centers for January 2025 fell inside the fitted
eclipse. None did using the data through 2019.
[See each star and what the check can't show](../benchmarks/double_wd/README.md)

### What if each measurement has an error bar?

Pass `dy=error` to Astropy's `BoxLeastSquares` and keep the same
`power` call. On 33 ZTF binaries, the two implementations agreed
on every periodogram, tie and mask. Each row sums CPU time for
428,950,215 trial periods, including reading and preparation.

| Same weighted calculation | Astropy | Rastropy | Speedup vs. Astropy |
|---|---:|---:|---:|
| [Likelihood](../benchmarks/weighted_bls/LIKELIHOOD.md) | 210.71 min | 23.40 min | **9.00×** |
| [Depth SNR](../benchmarks/weighted_bls/SNR.md) | 376.50 min | 23.20 min | **16.23×** |

Giving more weight to precise measurements changed which periods
won. Among 15 known systems in range, likelihood matches fell from
**five to one** and depth SNR matches from **six to three**.

<details>
<summary>See which published periods still matched</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/weighted_bls/recovery-mobile.svg">
  <img src="../benchmarks/weighted_bls/recovery.svg" alt="Only J1758+7642 matches under all four settings. The chart separates a match on the first maximum from a match at a later equal peak.">
</picture>

For J1637+4917 the winning peak moved four frequency steps. For four
other systems, at least one score switched to a box longer than 70%
of the orbit. These results describe selected binaries.

</details>

[Compare the times, code and refits](../benchmarks/weighted_bls/README.md) ·
[Explore both weights on your computer](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/weighted_bls/compare.html)

How much time can the Rust code still save? On the [same 33 complete
searches](../benchmarks/bls_complete/README.md), moving from AVX2
to AVX-512 saved **120 CPU seconds** for weighted likelihood and
**102 seconds** for weighted depth SNR. Neither equal-weight result
cleared the 5% threshold. This comparison uses two Rust builds.
The [source build](../benchmarks/bls_dispatch/README.md) now makes
that switch for eligible weighted fits on supported Linux x86-64 CPUs.
The `730d964` preview wheels use AVX2 on those machines.

We also checked [all four predictions on later dates](../benchmarks/score_forecast/README.md).
Depth SNR picked out fainter points on average under both weighting
choices. None passed the separate phase test. For 100 of the 132
predictions the observing dates alone made a pass impossible.

### What if the winning dip is wider than half an orbit?

In the weighted likelihood search, rejecting wide winners after the
fit left **one** published period match in 15 known binaries.
Limiting the fitted duration during the search gave **three**.
It also increased the number of candidates to inspect from eight
to 15. Both libraries agreed for each policy.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/half_orbit/comparison-mobile.svg">
  <img src="../benchmarks/half_orbit/comparison.svg" alt="Matching the first peak and passing the later cuts among 15 binaries. Matches rose from 1 to 3 with weighted likelihood and 5 to 6 with equal-weight likelihood. Depth SNR stayed at 3 with errors and 6 without.">
</picture>

[Inspect both new matches](../benchmarks/half_orbit/README.md) ·
[Compare fits on the same observations](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/half_orbit/compare.html)

The earlier variability screen would still have excluded one of
the two. Neither passed the later phase test. Changing the search
can affect which candidates reach an astronomer even when changing
the implementation preserves every answer.

### What would searching more stars buy you?

In [64 ZTF light curves](../benchmarks/eclipse_selection/README.md),
we added eclipses at three depths. Both implementations recovered
**5 of the 64 shallow signals** after the initial variability cuts
and **9 of 64** when we searched every star. The 47 extra searches
took 36.12 CPU minutes with Rastropy. Each dot below marks a signal
the cuts would have hidden.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/eclipse_selection/recoveries-mobile.svg">
  <img src="../benchmarks/eclipse_selection/recoveries.svg" alt="Across the same 64 stars, screened versus full searches recovered 5 versus 9, 19 versus 21 and 35 versus 36 as the injected eclipses deepened. With a magnitude limit at the middle depth, the counts were 17 and 19.">
</picture>

In the **original observations**, the extra searches yielded one
lead. It failed the phase test on later data. [Explore all 64 stars](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_selection/compare.html)
by saving the HTML file and opening it locally. It starts on a
simulated signal that passed the later test despite failing the
initial variance cut.

### How much time does screening save?

On the original 23,462 measurements, Astropy and Rastropy wrote
**identical candidate lists**. With the initial cuts, searching
seven stars was **13.31× faster** in Rastropy. Searching all 64
was **12.99× faster**, saving **6 hours 16 minutes** of CPU time.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/eclipse_budget/budget-mobile.svg">
  <img src="../benchmarks/eclipse_budget/budget.svg" alt="From CSV to CSV, seven stars took Astropy 41.39 CPU minutes and Rastropy 3.11. All 64 took 407.47 and 31.38 minutes respectively. Only the full search flagged a lead. It failed the later phase test.">
</picture>

Could Rastropy search all 64 in the time Astropy spent on seven?
It finished **10 minutes under budget** on this sample. Across
resampled batches the 95% interval ran from 7.7 minutes over to
24.5 minutes under. Allow for that uncertainty when planning a search.

[Count the trial periods before running](../benchmarks/eclipse_budget/README.md) ·
[Check the repeats and memory use](../benchmarks/eclipse_budget/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_budget/compare.html)
and open it locally to inspect a star or switch clocks.

<details>
<summary><strong>Other light curves</strong> · Kepler, short ZTF grids, simulations and a single eclipse</summary>

### How much faster are different searches?

Finding changes in the brightness of Kepler-69 and saving the intervals took
**17.85 seconds with Astropy and 70.5 milliseconds with Rastropy**.
Both produced the same 328 boundary values and byte-identical ECSV files.
That result covers one star. The complete Lightkurve transit notebook
saved a similar amount of time at a much smaller speedup.

<picture>
  <source media="(max-width: 640px)" srcset="../science/light-curves-mobile.svg">
  <img src="../science/light-curves.svg" alt="Astropy vs. Rastropy. Kepler transit notebook 32.50 s to 14.16 s, 2.30×. ZTF 64 white dwarf candidates 21.05 s to 57.0 ms, 368.92×. Kepler Bayesian Blocks 17.85 s to 70.5 ms, 253.08×. ZTF 32 stars 14.48 s to 137 ms, 106.05×.">
</picture>

Blue shows the original packages, including Astropy. Red shows the same
job with Rastropy. The ZTF clocks start with selected data in memory.
The 368.92× result is for a small grid of just 512 periods.
Both Kepler jobs read local files. Each pair uses one logical CPU.
[Inspect the times and 95% intervals](../science/README.md) or
[download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/science/compare.html)
to sort by seconds saved and inspect every paired run.

### Does a faster fit find the same flares?

In the [original study](../benchmarks/populations/README.md),
searching 434,164 Kepler measurements of **GJ 1243** took
**56.59 s with Astropy and 0.228 s with Rastropy** (247.29×).
Both wrote the same 5,974 candidate intervals. The two detectors
in the [flare study](../benchmarks/populations/README.md) illustrate
why agreement with Astropy and recovery of known events are separate
questions. A simple threshold recovered more catalog entries under
a loose rule. Bayesian Blocks matched more under the stricter rule.

With the earlier Rust solver, speedups were **10.50×**
for noise alone, **22.66×** for one excursion and **339.06×** for
frequent changes. The [new solver](blocks.md#how-fast-is-bayesian-blocks)
improves the first two cases. [Compare the original workloads](../benchmarks/populations/README.md)
or [download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/populations/compare.html)
to separate fitting time from reading, preparation and output.

### Can it recover a published eclipse?

The **368.92×** result above covers periods from 1 to 40 days.
[Keller et al.](https://arxiv.org/abs/2105.14028) searched much shorter
periods, from 0.004 to 0.1 days. Their search took about a week on 32
cores after filtering to 16,916 sources.

Searching [6,535,967 periods](../benchmarks/eclipse_grid/README.md)
for **ZTF J1637+4917** took **172.13 s with Astropy and 19.90 s
with Rastropy** (8.66×). The full search saved 152 seconds per run
on one CPU. Peak memory rose from 527 to 588 MiB.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/eclipse_grid/elapsed-mobile.svg">
  <img src="../benchmarks/eclipse_grid/elapsed.svg" alt="Full-grid Astropy vs. Rastropy search times. Observed ZTF J1637+4917 172.13 s to 19.90 s, 8.66×. Injected eclipses 7.33 s to 2.18 s, 3.37× and 216.96 s to 31.06 s, 7.02×.">
</picture>

The methods agreed on every fitted array and eclipse mask. **Both missed
the published period under the one-step rule.** Their first maximum
was 1.22 frequency steps away. A tied peak was 0.22 steps away and
selected the same 15 observations. Both synthetic injections passed.
[Download the interactive folds](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_grid/compare.html)
to compare the two peaks. See the [original experiment](../benchmarks/keller-bls/README.md)
and [research priorities](../research-priorities.md) for what this
can tell us about a larger search. The [33-system search](../benchmarks/keller_sample/README.md)
uses a longer observing window for this star. Its first peak matched.

</details>

## Transit predictions and observing windows

### Catalogs, exposure windows and transit predictions

On a [ZTF DR24 catalog with 2,483,883 visits](../benchmarks/development274/README.md),
the same PyArrow loader and Astropy calls took 159.21 seconds with stock
Astropy and 1.26 seconds inside `accelerate_tables(aggregate=True)`.
The median speedup was **126.17×** with a paired 95% interval of
119.38–133.14×. Switching to the [Rust reader](../table.md#keeping-rejected-visits-in-place)
as well gave 225.13×. Both smaller sizes had inconclusive controls.
This is one survey analysis on one machine. The broader workflow target
remains open.

For masked photometry, try the [FITS example](../scripts.md#variability-in-a-fits-catalog)
with `uv run python -m rastropy --scope tables-aggregate --audit examples/visit_scatter.py visits.fits`.
The [earlier ZTF DR24 study](../benchmarks/development273/README.md) compared
grouped standard deviation, MAD, sigma clipping and source selection.
All 90 runs matched within size. On 2,065,706 visits the observed median
fell from 159.91 to 2.63 seconds including file preparation. Variation
between independent Astropy controls made the speed comparison inconclusive.
In a separate [full-tile FITS check](../benchmarks/development273/FITS.md),
all five statistics matched stock Astropy for all 195,600 eligible objects.

### How fast is a transit search?

**Searching 32 ZTF light curves took 14.48 seconds with Astropy and
0.137 seconds with Rastropy** on one CPU. The paired speedup was
106.05× with a 95% interval of 104.93–106.37×. The same search ran
85.88× as fast for one star and 93.99× as fast for eight.

Blue shows Astropy, teal shows the prior Rust search and red shows
the new version. Rust sorts the occupied phase bins by position and
input order. It can then check four possible transit windows at once.
On 32 stars the new search was 1.52× as fast as the previous one.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development355/ztf-mobile.svg">
  <img src="../benchmarks/development355/ztf.svg" alt="Astropy, prior Rastropy and current Rastropy for ZTF field 558. 1 star 85.88×. 8 stars 93.99×. 32 stars 106.05×.">
</picture>

Both versions call Astropy's `BoxLeastSquares.power`. With an existing
model, trial periods and durations, the only code change is the scope.

```python
import rastropy

original = bls.power(periods, durations, method="fast")
with rastropy.accelerate_transit_search(workers=1):
    accelerated = bls.power(periods, durations, method="fast")
```

The chart includes converting magnitudes to flux, searching 2,048
periods per star, selecting the strongest signal and computing a mask
and fitted model. It starts with the selected light curves in memory.
The [second sample](../../examples/short_transits.py) comes from four other
ZTF fields and uses 512 periods and shorter transit durations.

For 64 white dwarf candidates, runtime fell from 21.05 seconds to
57 ms. The paired speedup was **368.92×** with a 95% interval of
366.10–372.79×. Both tests used one logical CPU per job. The 512
trial periods cover 1–40 days. The [published eclipse search](../benchmarks/keller-bls/README.md)
uses much shorter periods and millions of trials.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development355/holdout-mobile.svg">
  <img src="../benchmarks/development355/holdout.svg" alt="Astropy, prior Rastropy and current Rastropy for White dwarf candidates. 4 candidates 240.52×. 16 candidates 333.45×. 64 candidates 368.92×.">
</picture>

Use `uv run python -m rastropy --scope transit-search --audit search.py`
to keep existing Astropy imports. See the [timings and paired intervals](../benchmarks/development355/REPORT.md),
[parity checks](../benchmarks/development355/PROOF.md) and
[interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development355/compare.html).
These are targeted searches on sparsely sampled stars. The [complete
Kepler-69 notebook](images.md#how-much-faster-are-sky-maps-and-light-curves)
also loads files and plots the results. Its measured gain remains 2.30×.

### Exposure windows and transit predictions

For time arithmetic, use [UTC exposure windows](../time-offsets.md).
A column of photon times plus a row of offsets produces an array of
start, midpoint and end times. The same Rust path supports single dates
and paired durations. The UTC calculation advances in atomic time so
a window can cross a leap second.
The [Fermi exposure study](../benchmarks/development277/README.md)
measured 5.38× to 8.27× over Astropy on a GitHub runner. For 3,776,789
photons the complete calculation took 0.698 seconds and used 545 MiB
peak RSS including verification. All three controls passed. The
[synthetic edge check](../benchmarks/development277/BOUNDARIES.md)
shows when UTC arithmetic in both libraries gives a different decision
from comparing endpoints in mission seconds.

For repeated transits, use the [Kepler example](../time-scales.md#predict-transit-windows).
It keeps Astropy imports and uses Rust to scale and combine two-part
dates. For all 8,054 DR25 signals, the calculation of 3,959,855 windows
took 0.451 seconds with the scope and 1.918 seconds with stock Astropy.
The [paired comparison](../benchmarks/development282/REPORT.md)
measured 4.25× for this calculation. CSV loading and FITS output were
outside the timer.

For observing plans, `uv run python -m rastropy --scope observing plan.py`
reuses exact dates across a full night and short exposure checks.
The [Astroplan study](../benchmarks/development271/README.md) records
the original tutorial failure, the corrected scheduler and visibility
windows for up to 1,024 SDSS targets.

For repeated observations, [`rastropy.coordinates.get_body`](../bodies.md)
shares the Sun or Moon light-time calculation across identical instants.
Existing Astropy and Astroplan scripts can use `--scope observing --scope time-scales`.
The [lunar illumination study](../benchmarks/development270/README.md)
checks the original Astroplan calculation, both accelerated paths
and a NumPy alternative on up to 732,246 NEOWISE detections.

For new image grids, import [`pixel_to_pixel`](../wcs-reuse.md#project-a-grid-once)
from `rastropy.wcs.utils` or run an existing Astropy script with
`--scope pixel-mappings`. Each call projects the input positions
in blocks without saving coordinates. Use `--scope reproject-mappings`
to reuse checked mappings and sample supported FITS image planes in Rust.
Eligible grids with at least
262,144 positions can use up to four workers by default.
Use `rastropy.accelerate_pixel_mappings(workers=1)` for a serial run.
