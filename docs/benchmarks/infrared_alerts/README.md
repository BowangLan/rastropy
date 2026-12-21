# What does a single bright visit add to a WISE flare search?

A 90-day flare can fall entirely between visits. Even if it is
visible once, our [original rule](../infrared_cadence/README.md)
needs two bright visits. We kept every original candidate and
listed isolated coincidences in W1 and W2 separately for review.

With simulated **+50% flux in both bands**, we recovered **9.57%**
of all 90-day starts, up from zero. Only **12.79%** had a visit in
the pulse and another outside it. Among those, the extra list
recovered **74.81%**. All 582 field sources count equally, including
270 with no usable visits.

<picture>
  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">
  <img src="recovery.svg" alt="For a simulated 180-day flare, the two-visit rule recovered 0.71% of all starts. Reviewing isolated visits raised this to 18.38%. At one year the change was from 17.34% to 22.46%.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_alerts/compare.html)
and open it locally. Change brightness or duration, inspect every added
host, toggle a simulated change in just one band or compare timings.
[Results and uncertainty](REPORT.md) · [Study design](METHOD.md) ·
[Proof and limits](PROOF.md) · [Data credits](../infrared_controls/METHOD.md#data-credit)

## Would the extra alerts be useful?

On the unaltered photometry, 15 of 16 extra alerts on catalog hosts
fell within 90 days of the published date. The other was 179.51 days
late. Counts are per source. Those dates and our measurements come from
related WISE data. We cannot identify a new astrophysical event from
this check alone.

A [separate exposure check](../wise_split/README.md) split each
visit into alternating measurements. Only **5 of 16** extra alerts
repeated at the same visit on both sides. Four repeated in every
one of 32 random splits.

| Sample | Sources | With enough visits to fit | Original candidates | Extra alerts | Date matches before → after |
|---|---:|---:|---:|---:|---:|
| Published hosts | 582 | 565 | 116 | 16 | 109 → 124 |
| Nearby field sources | 582 | 278 | 0 | 0 | 0 → 0 |

A field match uses the paired host's reference date. The field objects
can vary and many lack observations. Zero extra alerts gives a 95%
Wilson upper bound of 6.56 per 1,000 under independent sampling.
The true false-alarm rate is unknown.

One real source illustrates a risk. Its W2 fit marked 18 of 20 visits
high. **Changing W1 alone** at any of those visits was enough to
trigger a two-band alert. The experiment uses the entire light curve,
including later data. A real-time alert system would need a separate test.

## Astropy vs. Rastropy

On one CPU, the single-visit experiment fell from **50.66 to 3.28
seconds**. That saves **47.39 seconds** per run using paired rounds.
Fitting alone went from **47.79 seconds to 416 milliseconds**.

<picture>
  <source media="(max-width: 640px)" srcset="timing-mobile.svg">
  <img src="timing.svg" alt="Rastropy was 15.49 times faster for the experiment and 114.96 times faster for the Bayesian Blocks fits alone.">
</picture>

The experiment starts with prepared visits. It includes generating
signals, fitting, choosing candidates and counting recoveries.
With Rastropy, **85.9% of CPU time** went to the work after fitting.
Median peak memory rose from 153.3 to 158.8 MiB. The timing excludes
file reads and the separate [two-visit experiment](../infrared_cadence/REPORT.md#how-much-does-a-faster-solver-save).

[Paired estimates, intervals and memory](TIMING.md) ·
[All eight rounds with repeats](visits.csv) · [Verified record](record.json)

## Compare the methods on your machine

Astropy supplies the reference Gaussian Bayesian Blocks fits. The
[review function](../../../examples/wise_followup.py) uses the existing
fits without adding another pass. Astropy and Rastropy agreed on
all **57,154** fits in the paired and injected samples above. The
[Rust implementation](../gaussian_pruning/PROOF.md) can skip candidate
boundaries under a conservative numerical bound.

```diff
-from astropy.stats import bayesian_blocks
+from rastropy.stats import bayesian_blocks
```

For a working example, start with a [locked checkout](../../../README.md#install-with-uv).
The commands below use the **larger original set of 823 hosts** and
all 317,755 archived exposures. They require no network once dependencies
are installed. The FITS and CSV paths must be new.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.convert "$out/exposures.fits"
uv run --locked --no-sync python -m examples.wise_followup "$out/exposures.fits" "$out/astropy.csv"
uv run --locked --no-sync python -m examples.wise_followup "$out/exposures.fits" "$out/rastropy.csv" --rust
cmp "$out/astropy.csv" "$out/rastropy.csv"
```

On Linux x86-64 with the [full preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2)
we got identical CSVs containing **238 original candidates and 38
additional alerts**. The `kind` column separates `run` from `review`.
Only selected sources are written. The `passes` column is a variability
diagnostic. It does not remove candidates.

A fresh conversion of magnitudes to flux can change the last bits of
the scores. Compared with the [fixed paired visits](../infrared_controls/evidence/stock/replay.json.xz),
this conversion changed 44 of 132 shared scores. All those candidates,
their categories and their dates matched. Compare implementations on
the same inputs.

## Verify the paired experiment

Use the [full environment](../../../README.md#install-with-uv) and
run these commands from the project root. The first compares the
reconstructed selections and calendar weights, verifies the timing
journal and checks all 13 output files. The second refits both ways, checks native dispatch
and compares both sets of fit and decision bytes.

```sh
uv run --locked --no-sync python -m docs.benchmarks.infrared_alerts.charts --check
uv run --locked --no-sync python -m docs.benchmarks.infrared_alerts.records --refit --both
uv run --locked --no-sync python -m pytest -q tests/test_wise_followup.py tests/test_wise_alert_results.py tests/test_wise_alert_timings.py
```

[Observed sources](observed.csv) · [Injection outcomes](injections.csv) ·
[All 49 settings](rates.csv) · [Fit archive](evidence/stock.json.xz) ·
[Counts and digests](summary.json) · [Independent audit](audit.py)

With the measured revision in your Git history, add `--git` to
the first command to compare each measured source against that commit.
