# Do more observations or a wider search find more binaries?

**More observations helped. A wider period range changed nothing.**
We searched ZTF photometry of seven known double white dwarfs. Adding
2020–23 to the earlier data raised the number of published periods
recovered from **1 to 3 of 7**. The other four fits landed on exactly
half the published period.

<picture>
  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">
  <img src="recovery.svg" alt="With data through 2019 one of seven first peaks matched the published period and two matched half of it. With data through 2023 three matched and four matched half. Searching all seven took 383.7 CPU minutes with Astropy and 27.2 with Rastropy.">
</picture>

Astropy and Rastropy returned the same answers in every search. The
largest one took **383.7 CPU minutes with Astropy and 27.2 with
Rastropy**, or **14.11× faster** (95% interval 12.10–16.70).
Rastropy searched all the data in less CPU time than Astropy needed
for the observations through 2019.

[Study plan](METHOD.md) · [Timing plan](TIMING.md) · [All 28 fits](fits.csv) ·
[56 process costs](visits.csv) · [Speedups and controls](speedups.csv)

## What did each change buy?

A match needs the **first** maximum within one frequency step of the
published period. We fixed the step for each star from the data
through 2019, so the longer data get no looser rule.

| Data | Periods searched | Published period | Half of it | Neither | Astropy CPU | Rastropy CPU | Paired speedup |
|---|---|---:|---:|---:|---:|---:|---:|
| Through 2019 | 0.004–0.1 days | 1 | 2 | 4 | 65.8 min | 4.2 min | **15.67×** (14.13–17.65) |
| Through 2019 | 0.004–0.2 days | 1 | 2 | 4 | 103.2 min | 5.7 min | **18.18×** (16.74–20.07) |
| Through 2023 | 0.004–0.1 days | 3 | 4 | 0 | 250.3 min | 21.5 min | **11.63×** (9.88–13.94) |
| Through 2023 | 0.004–0.2 days | 3 | 4 | 0 | 383.7 min | 27.2 min | **14.11×** (12.10–16.70) |

**Why didn't the wider range help?** Three of the published periods
exceed 0.1 days, so only the wider search could match them. In each
case a period near half the published one, already in the original
range, scored higher. A binary with two similar eclipses per orbit
can look like one eclipse at half the period. Doubling a candidate
period and folding again is a cheap follow-up check.
We gave these fits no credit as direct matches.

All three matches through 2023 are among the five stars new to this
project. Two also met a stricter rule using the finer step of the
longer data. J0720+6439 landed 1.50 of those finer steps away.
For J2249+0117 the shorter data gave thousands of equally strong
peaks. One was at the published period, but the first was not.

## Did the predictions hold up in 2025?

We compared each fitted eclipse center with the published ephemeris
near 2025 January 1, more than a year after the last fitted observation.

| Star | Through 2019 | Through 2023 |
|---|---:|---:|
| J0221+1710 | −70.7 s | **−12.4 s** |
| J0238+0933 | −146.0 s | **−4.6 s** |
| J0720+6439 | −45.7 s | **+11.4 s** |
| J1110+7445 | +96.3 s | **+6.2 s** |
| J1356+5705 | +29.3 s | **+8.3 s** |
| J1758+7642 | −34.6 s | **−3.3 s** |
| J2249+0117 | +1,627.4 s | **+1.5 s** |

Positive means our prediction is late. Bold offsets fall inside the
fitted eclipse. That was true for **none of seven** fits through 2019
and **all seven** through 2023. A fit at half the period predicts
twice as many eclipses, so this check cannot tell the primary eclipse
from the secondary. The publication can include some of the same
observations. This is a comparison of two ephemerides.

We also looked for dimming in 1,729 observations from 2024–25. The
fitted eclipses last 0.7–1.4 minutes, so most windows caught fewer than five
points. Only J1110+7445 and J1356+5705 could have passed the
[phase test](../PHASE.md) on these dates. **J1110+7445 passed**,
with seven points inside the window. Its phase fraction was 0.00047
against a cutoff of 0.00179. Both period ranges gave the same fit.

## What do these numbers leave out?

These binaries were already known, some of them from ZTF. Seven
stars cannot give a survey's completeness, false alarm rate or yield.
The timing intervals resample these seven star and host pairs.
Each star ran on its own GitHub runner with one CPU per process.

Every process hashed its outputs and tested for ties inside the
timed section, on both sides. Peak memory for a whole process was
91.8 MiB with Astropy and 105.3 MiB with Rastropy. All four timing
comparisons passed their repeat checks. None reached 100×.

## Try one star

From a [source checkout](../../../README.md#install-with-uv) with
Rastropy installed, search the data through 2019 for one star. Remove
`--rust` to run Astropy and add `--extend` for the wider range. The
Rust search can take a minute or two on a CPU without AVX-512.
Astropy takes much longer.

```sh
uv run --locked python -m examples.double_wd_search --star J0221+1710 --through 2019 --rust
```

The [program](../../../examples/double_wd_search.py) calls the same
Astropy `BoxLeastSquares.power` in both cases.

```python
with rt.accelerate_transit_search(workers=1):
    fit = model.power(periods, durations, objective="snr", method="fast", oversample=10)
```

## Check the results

The [verifier](verify.py) reads the seven journals from
[one workflow run](https://github.com/BowangLan/rastropy/actions/runs/50869003810).
It checks the order of all 56 processes, their inputs, builds and
dispatch, and requires identical science from all four processes for
each star and window. The options below also compare the measured
source files, rebuild all 428,826,110 trial periods and refit all
8,531 recorded maxima with Astropy.

```sh
uv run --locked python -m docs.benchmarks.double_wd.verify --git --grids --refit
uv run --locked python -m docs.benchmarks.double_wd.report --check
```

All eight output arrays had equal digests in the matched runs. This
is empirical agreement on these inputs and this build. The [timing
plan](TIMING.md#numerical-obligations) separates what follows from
an argument and what we only measured.

## Data credit

Observations are from the [Zwicky Transient Facility](METHOD.md#data-credit).
The published periods and epochs are from [van Roestel et al.](https://arxiv.org/pdf/2505.15580#page=8)
