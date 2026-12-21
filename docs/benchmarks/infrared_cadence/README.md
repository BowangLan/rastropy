# Would WISE catch a flare between visits?

We added rectangular pulses to two infrared bands on the actual
observing dates of **582 field sources**. With a 50% increase in
flux lasting a year, the search recovered **17.34% of possible
start dates**. With the same increase lasting 180 days, it recovered
**0.71%**.

A short event may appear in only one visit. The
[single-visit review comparison](../infrared_alerts/README.md)
asks which recoveries that adds and how many extra alerts result.

<picture>
  <source media="(max-width: 640px)" srcset="calendar-mobile.svg">
  <img src="calendar.svg" alt="At plus 50 percent flux, recovery was zero for 30 and 90 days, 0.71 percent for 180, 8.45 for 270, 17.34 for 365, 20.04 for 540 and 22.06 for 730 days.">
</picture>

[Download the interactive experiment](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_cadence/compare.html)
and open it locally. Move the flare across a source's visits, change
the duration or brightness, or compare sources with different visit
counts. Switch between CPU and elapsed time to inspect all eight rounds.

## Where did the rest go?

For a 365-day pulse, **79.52%** of possible starts lacked coverage.
Our rule needs at least two visits inside and one outside. Among the
remaining **20.48%**, the search recovered **84.64%**. A high chance
of detection when observed can coexist with low overall recovery.
Even doubling the flux gave just **20.34%** across all start dates.

Each source has the same weight, including the 270 with no usable
visit. We integrated over the whole start interval instead of drawing
a few random dates. The [derivation](PROOF.md) shows why this is
exact for the adopted pulse, dates and recovery rule. We assume a
uniform start time and unchanged errors. This experiment uses measured
photometry with artificial signals. The objects' true variability is
unknown, and a physical flare can change in color and shape.

## Astropy vs. Rastropy

<picture>
  <source media="(max-width: 640px)" srcset="timing-mobile.svg">
  <img src="timing.svg" alt="Astropy versus Rastropy on the same 95,490 fits. The experiment took 91.88 versus 6.12 CPU seconds. Fitting took 86.48 versus 0.733 seconds.">
</picture>

The public [Astropy 7 preview](../doctor_check/README.md) saved
**85.73 CPU seconds** per experiment. Fitting was **117.48× faster**
(95% interval 116.55–118.09). Creating the signals and checking
detections took the whole gain to **14.98×** (14.80–15.12). Median
peak process memory rose from **196.1 to 201.7 MiB**. The timing starts
with 3,996 prepared visits. For the cost of also reading exposures,
see the [FITS-to-CSV experiment](../infrared_controls/README.md).

The only change in the fitting call is the import.

```diff
-from astropy.stats import bayesian_blocks
+from rastropy.stats import bayesian_blocks
```

Both solvers placed the same **567,479 boundaries** in **95,490 fits**
and selected identical runs. The experiment uses 9,549 distinct visit
slices at five amplitudes and two bands. The dispatch audit observed
95,490 Rust calls with no fallback. Equal files and independent replay
establish agreement on these measurements. They do not prove identical
behavior on every light curve.

## Do larger errors explain missed flares?

<picture>
  <source media="(max-width: 640px)" srcset="errors-mobile.svg">
  <img src="errors.svg" alt="Recovery was 59.60 versus 19.85 percent in the lower and higher error groups. Matching the mix of visit counts gave 48.75 and 50.28 percent.">
</picture>

Sources with smaller reported errors also had more observations.
Giving the two groups the same distribution of visit counts changed
the gap from +39.76 to −1.53 percentage points. Only seven counts
occurred in both groups. This [additional check](REPORT.md#what-if-both-groups-had-the-same-mix-of-visit-counts)
was chosen after inspecting the data. It cannot separate cause and effect.

## Inspect and reproduce

[Full results](REPORT.md) · [Study plan](METHOD.md) · [Data credit](../infrared_controls/METHOD.md#data-credit)
· [Source and date totals](sources.csv) · [Rates and intervals](rates.csv)
· [CPU and elapsed nanoseconds](visits.csv) · [Run and checksums](record.json)

Use the [locked checkout](../../../README.md#install-with-uv). The first
command verifies the journal and public build identifiers, independently
recounts the calendar and regenerates the CSV files, report and charts.
The second also verifies the timed Git tree, refits every curve with
Astropy and replays the detector. Use a full clone for `--git`. These
checks use local data.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.infrared_cadence.charts --check
uv run --locked --no-sync python -B -m docs.benchmarks.infrared_cadence.charts --check --git --refit
uv run --locked --no-sync python -m pytest -q tests/test_infrared*calendar*.py
```

For a fresh measurement on Linux x86-64, use a clean checkout and a
new output directory. The [driver](measure.sh) downloads the same
wheel and creates a separate uv environment. It uses one logical CPU.
The [hosted measurement](https://github.com/BowangLan/rastropy/actions/runs/50769146353/job/156667219296)
took about 35 minutes.

```sh
mkdir -p benchmark-results
bash docs/benchmarks/infrared_cadence/measure.sh benchmark-results/wise-calendar
```
