# Can we fit millions of short light curves without changing the selections?

Yes for these **simulated** light curves. Astropy and Rastropy returned
the same 7,338,268 boundary values, detections and classifications for
two million series. Screening took **25 min 23 s with Astropy and
18.67 s with Rastropy**. Both methods missed the same faint signals.
At four times the median visit error, they recovered 41% of isolated
flashes and 83% of three-visit plateaus.

<picture>
  <source media="(max-width: 640px)" srcset="screening-mobile.svg">
  <img src="screening.svg" alt="Astropy 1,522.64 s and Rastropy 18.67 s. At four times the median visit error both recovered 41.2% of flashes, 83.1% of plateaus and 74.1% of dips. They flagged 1,537 of 500,000 quiet light curves.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/variability/compare.html)
and open it locally. Pick the number of visits and click a percentage
to see the numerator, denominator and 95% interval. Switch between
**Multiple blocks**, **Any event flagged** and **Recovered signal**
to see what the detector adds.

[All counts, confidence intervals and clocks](REPORT.md) ·
[Predeclared method](METHOD.md) · [Solver and proof obligations](PROOF.md) ·
[Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50657138067) ·
[Observed stars, galaxy and X-ray events](../populations/README.md)

## The signal and the selection rule

The observations supply **times and uncertainties**. The measurements
in this experiment are simulated. We kept the first 8, 12, 16, 20 or
22 W1 visits of [SDSS J010320.39+140152.5](METHOD.md#observing-template)
and scaled the errors by the median for that length. We generated
independent Gaussian noise on a known zero baseline. Three quarters
of the objects have a signal at one or more sampled visits. No source
selection or model of the time between visits is included.

1. **Split.** Bayesian Blocks finds more than one interval. The prior
   follows [equation 3 in the Flaires study](https://www.aanda.org/articles/aa/pdf/2025/03/aa51340-24.pdf#page=4).
   The prior alone allows a split on 172,735 of 500,000 quiet curves.
2. **Flag.** The [detector](../../../examples/sparse_survey.py) looks for a
   fitted subinterval whose weighted mean is at least four formal errors
   from zero. It has no access to the injected labels. It flags 1,537
   quiet objects, **0.307%** with a 95% Wilson interval of 0.292–0.323%.
   Choosing and testing an interval on the same data makes a nominal
   four-sigma cut an unreliable guide to the false alarm rate.
3. **Recover.** The direction must also agree and the intersection must
   cover at least half the union of true and fitted visit indices.
   Each object counts at most once. The results below use 100,000
   trials per shape at four times the median visit error.

| Injection | Flagged | Recovered | Recovery and 95% Wilson interval |
|---|---:|---:|---:|
| Flash, one bright visit | 42,749 | 41,227 | 41.23% [40.92, 41.53] |
| Plateau, three bright visits | 86,169 | 83,096 | 83.10% [82.86, 83.33] |
| Dip, two faint visits | 75,521 | 74,058 | 74.06% [73.79, 74.33] |

The quiet fraction flagged increased with visit count. Different
duration, cadence and noise distributions can change these rates.
The table gives results for observed visit indices only. Gaps could
hide whole events. Correlated systematics, intrinsic variability,
estimating the baseline and combining both infrared bands remain
open. These simulations cannot establish the completeness of a
published catalog or its rate of false discoveries.

| Visits | Quiet flags per 100,000 | Astropy | Rastropy | Paired speed [95%] |
|---:|---:|---:|---:|---:|
| 8 | 119 | 168.02 s | 3.61 s | 46.51× [46.31, 46.67] |
| 12 | 195 | 240.99 s | 3.67 s | 65.58× [65.35, 66.05] |
| 16 | 332 | 310.87 s | 3.73 s | 83.27× [82.90, 83.62] |
| 20 | 409 | 385.73 s | 3.82 s | 100.94× [100.68, 101.32] |
| 22 | 482 | 417.03 s | 3.84 s | 108.63× [108.48, 108.82] |

Each row times 400,000 curves including 100,000 quiet ones. Visit
lengths ran in a fixed order. These are exploratory slices within the
primary experiment. The **combined 81.60×** is the relevant comparison
for its balanced mix.

## What the stopwatch includes

Only the import changes between the two implementations. Both call
`bayesian_blocks(t, x, error, fitness="measures", ncp_prior=prior)`
once per curve. Astropy evaluates candidate blocks in Python and
NumPy. The [native solver](../../../rust/src/measure_blocks.rs) handles
input preparation, the ordered recurrence and edge construction for
these short series. Both then use the same Python/NumPy detector.

| Simulated objects | Matched rounds | Astropy total | Rastropy total | Paired speed [95%] |
|---|---:|---:|---:|---:|
| [16,000](medium.json) | 8 | 8.388 s | 0.123 s | 67.80× [65.80, 70.37] |
| [200,000](large.json) | 20 | 103.55 s | 1.443 s | 71.89× [71.57, 72.47] |
| [2,000,000](super.json) | 100 | 1,522.64 s | 18.67 s | 81.60× [81.31, 81.86] |

- The primary run saved 1,503.98 s in total. **Fitting alone** took
  1,521.87 s versus 17.97 s (84.66×). Peak process memory was
  86.77 MiB versus 86.95 MiB. The job streamed batches of 4,000 curves
  per length. It never held two million fits at once.
- The clock includes computing the prior, the Python loop, fitting,
  locating blocks and producing flags. Rust dispatch counters are
  active. Excluded work comprises retrieval, exposure aggregation,
  simulation, scoring against labels, validation and process messaging.
  For an example including file input, see the
  [two-band observed measurements](../populations/README.md).
- Each tier used its own host with one logical CPU and four persistent
  processes. Each implementation had a separate repeat. Every timed
  round used a fresh draw seen by all four workers, after an unscored
  warm-up. Every accelerated call reached Rust. All paired results
  use medians of within-round ratios and 10,000 bootstrap samples of
  complete rounds. Intervals describe repeatability on those hosts.
  The 12-visit slice in the smallest job failed its repeat checks.
  We withhold that comparison. We never pool the three jobs.
- Raw records check the input state, return arrays, detection rows
  and flags. Full local refitting reproduced every digest. Separate
  [small tests](../../../tests/test_sparse_survey.py) use direct sets
  of visits and scalar sums to check the detector independently.
  This is empirical agreement on these inputs. The mathematical
  claims and remaining numerical risks are [documented separately](PROOF.md).

## Try both imports with the actual photometry

From the project root, after [installation](../../../README.md#install-with-uv),
run the example on the [frozen observations](neowise.csv).

```sh
uv run --locked --no-sync python -m examples.neowise_blocks docs/benchmarks/variability/neowise.csv
uv run --locked --no-sync python -m examples.neowise_blocks docs/benchmarks/variability/neowise.csv --rust
```

This reads real fluxes. Each band retains 277 of 288 exposures and
22 visits. W1 produced 19 boundaries and W2 produced 17. Check the
counter for two Rust calls. The fitted boundaries alone give no
classification of the galaxy.

## Audit or repeat the comparison

```sh
uv run --locked --no-sync python -m docs.benchmarks.variability.charts --check
uv run --locked --no-sync python -m docs.benchmarks.variability.verify --git --solve
uv run --locked --no-sync pytest -q tests/test_sparse_survey.py tests/test_sparse_results.py
```

`--git` needs the [measured revision](https://github.com/BowangLan/rastropy/commit/f83820ae231fea91cffb5bf65a03685ebe9dc93d)
in local history. Omit it on shallow clones. `--solve` uses the installed
release build to replay all fits and flags. Use `--inputs` to regenerate
only inputs. The default verifies the stored records and comparisons.
To time all four processes on fresh runs, use the
[reproduction commands](METHOD.md#reproduce) at the measured revision.
Data credit goes to [NEOWISE and NASA/IPAC IRSA](METHOD.md#observing-template).
