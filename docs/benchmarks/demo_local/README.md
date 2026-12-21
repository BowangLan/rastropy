# Compare Astropy and Rastropy on your computer

How much time does Rust save on two common ways to analyze one star?
The offline demo compares **the same Astropy calls**, once as installed
and once inside an acceleration scope. You get a chart with the timings,
the code, the observations and the fit. Nothing is downloaded or sent by
the demo.

[Save the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local/installations.html) and
open it locally. Select a platform, Astropy, Python and measurement.
**Fresh install** shows a new download. **Wheel check** shows the
same build when it was first tested. All [18 fresh installs](public/README.md)
matched Astropy. Both methods were measurably faster on all 12 Linux
installs. The six macOS runs had noisy repeats.

Speedups held up across [both measurements](public/README.md#which-comparisons-held-up)
on eight builds for Bayesian Blocks and 12 for the eclipse search.
See [all 18 wheel checks](v2/README.md) or read why the
[first 18 measurements](v1/README.md) prompted a change in
the timing schedule.

## Try it

Use either [preview wheel](../../wheels.md) in a new environment
with [uv](https://docs.astral.sh/uv/reference/cli/). For Astropy 7.2.4
the complete example is

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt
.venv/bin/rastropy doctor --probe
.venv/bin/rastropy demo --out my-times
.venv/bin/rastropy demo --check my-times
```

With the [repository checkout](../../../README.md#install-with-uv)
and a Rust toolchain, the equivalent commands are

```sh
uv sync --locked --python 3.12 --extra timeseries
uv run --locked --no-sync rastropy demo --out my-times
uv run --locked --no-sync rastropy demo --check my-times
```

Use a **new** directory for each run. Open `my-times/compare.html`
locally. Switch between CPU and elapsed time. Inspect the observations
in date order, across one orbit or around the eclipse. The HTML includes
all the data needed to draw the chart. Keep `my-times/timings.json`
beside it if you want to recheck your result. Omit `--out my-times`
for a terminal summary alone.

| What you see | What it means |
|---|---|
| A speedup or slowdown | Both implementations ran, answers matched and both repeat checks passed |
| Inconclusive | Stable repeats, but too little evidence for a directional claim |
| Noisy repeats | At least one implementation varied too much to quote a ratio on this clock |
| Astropy fallback | No Rust timing for that method. Check the reason and run `rastropy doctor --probe` in the same environment |

The exit codes are 0 for completed measurements or a successful check,
1 for a verification or file error, 2 for incorrect arguments and 3 if
any method fell back. A saved fallback report can also pass `--check`.
Run with standard floating-point settings on an otherwise idle computer.
A single run on a busy machine can be misleading. Keep the noisy runs
when comparing builds.

## What do the two calls measure?

| Method | Question | Inputs | What to compare |
|---|---|---|---|
| [Bayesian Blocks](../../robust-statistics.md) | Where did the measured brightness change? | All 897 detections and their magnitude errors, `fitness="measures"`, `p0=0.05` | Every block boundary |
| [Box least squares](../../transit-search.md) | Which nearby period gives the strongest eclipse? | Unweighted, 8,193 periods, 13 durations, `method="fast"`, `objective="likelihood"`, `oversample=10` | All eight arrays, the first peak, how many peaks tie and the observations inside the best eclipse |

The [demo source](../../../src/rastropy/_demo.py) calls the same
`bayesian_blocks` and `model.power` functions in both cases. Only the
Rastropy arm enters `accelerate_bayesian_blocks()` or
`accelerate_transit_search(workers=1)`. Astropy still prepares the
period search and constructs the public result. The interactive view
uses Astropy’s `transit_mask` at the winning period.

The star is **J1637+4917** from [Keller et al., Table 1](https://arxiv.org/abs/2105.14028).
We use public [ZTF](https://irsa.ipac.caltech.edu/Missions/ztf.html) photometry
from the [IRSA light curve service](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html).
See the [selection, credits and limitations](../keller_sample/METHOD.md),
[original rows](../keller_sample/epochs.csv) and [packaged numbers](../../../src/rastropy/_demo_observations.py).
Sort by HJD, subtract the first date, shift each filter to the red
filter’s median, then negate magnitudes so that dimmer measurements
are lower. This is a detection statistic in magnitudes. A physical
eclipse depth would need a flux model and a treatment of filter response.

**This is a focused timing check.** The period is known before we start.
For a baseline of `T` days, take indices 1,623,598 through 1,631,790
inclusive and compute `1 / (10 + index × 0.0005 / (0.1 × T))` days.
The center is the frequency step nearest the published 0.04270769 days.
The durations in days are the stored binary64 values of
`0.0005 × 10^(i/10)` for `i = 0…12`, evaluated once on x86-64.
Storing them avoids changing the inputs with a different math library.
The local reference found 33 boundaries, a peak at 0.0427076929 days
and 11 detections in eclipse. Testing this known period cannot establish
survey recovery. See the [two full bands on 33 stars](../bls_screen/README.md)
and the [shorter observing window with tied maxima](../keller-bls/README.md).

## Timing and verification

* Each method gets one untimed call per implementation, then eight
  rounds. The four groups are Astropy, Rastropy and a repeat of each.
  There are no automatic retries.
* Each period search round visits each group once. A seeded Williams
  design gives every group each position once and each other group as
  predecessor once per set of four rounds.
* Each Blocks round starts with an untimed visit. Its next 16 visits
  cover every ordered pair of groups once, including a group following
  itself. Average each group's four visits within each round. All
  128 timed visits count. See the [schedule and checks](METHOD.md).
* One visit measures two Blocks calls or one period search. Wall and
  process CPU clocks include scope entry and exit, dispatch recording,
  the calls and returning the arrays. Imports, input and model creation,
  opening the recorder, validation, masks, plotting and file I/O are
  outside. The chart shows median time **per call**.
* Speedup is the median of the eight within-round Astropy/Rastropy
  ratios. Resample whole rounds with replacement 10,000 times using
  seed 3821026. The interval uses the 2.5th and 97.5th percentiles.
  Withhold the ratio if either original/repeat interval leaves
  [0.95, 1.05]. Report faster for a median above 1.05 and a lower
  bound above 1. Report slower for a median below 0.95 and an upper
  bound below 1. Compute the two clocks separately. These intervals
  describe variation in one process on this input.
* Each call group must preserve input values and layout, BLS model
  fields and identities, NumPy error policy and the checked Astropy
  bindings. Check result types, order, dtype, shape, flags, ownership,
  finite values, separate arrays and SHA-256 of all numeric output
  bytes. Reject changed paths or a missing Rust record. The tests
  [reconstruct the data and check failures](../../../tests/test_timeseries_demo.py).
* `--check` uses the same installation and reruns both answers without
  timing. It verifies the input digests, recorded native extension,
  package versions and architecture, execution paths, schedule,
  estimates and regenerated HTML. It cannot authenticate a clock
  reading, prove the computer was idle or detect a deliberately
  replaced, internally consistent record.

**What is proved?** The inclusive bounds give 8,193 trials. Counting
positions and ordered neighbors establishes balance for this finite
schedule. Agreement of numerical results is empirical, conditional
on the local Astropy, CPU, floating-point settings and collision-free
digests. The check does not inspect transient writes, allocations,
hardware status flags or every possible input. Cross-platform bitwise
identity remains [a separate question](../doctor_check/PHASE.md).
Use [your own script](../../profile.md) for a pipeline estimate.
