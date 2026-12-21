# Which part of the WISE search became faster?

The [measured run](https://github.com/BowangLan/rastropy/actions/runs/50784935351) used
one logical CPU on an Intel(R) Xeon(R) 6975P-C on Linux x86-64. It compared
Astropy 7.2.4 with the
[public Rastropy preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2)
on Python 3.12.16 and NumPy 2.5.5.
[Measurement code](https://github.com/BowangLan/rastropy/tree/0f1526328e12655a72c6a78c926e8aba89444944/docs/benchmarks/infrared_alerts) ·
[Design](METHOD.md#verify-and-measure-the-same-work) · [Recovery](REPORT.md)

![Median CPU costs for the full experiment and just the fits](timing.svg)

We started with **10,723 prepared visits**. For each of 3,962
field visits with baseline coverage we generated seven changes.
We counted 28,898 light curves including the
unaltered hosts and fields. Fitting used the same two bands in both
implementations. We kept the original two-visit candidates, reviewed
isolated peaks and counted recoveries across all start dates. Reading
the archive, comparing answers, checking catalog dates, resampling
and plotting are outside the clock. The timing covers the single-visit
study only. It excludes the earlier study of pulses spanning multiple visits.

## What matched?

In separate untimed processes, dispatch tracing verified
**57,154 calls to the Rust solver and no fallbacks**. The
two archives were byte-identical, including 312,679
block edges. Every measured process matched the Astropy fingerprints
of the inputs, fits, baselines, decisions and recovery counts.
The [saved fits](evidence/stock.json.xz) also match the earlier
local replay. This is an empirical check for these data and builds.

## Timing and repeatability

Times below are in seconds. The medians and paired comparisons use
eight rounds. The saving and ratio are medians of **within-round**
differences and ratios. We report 95% intervals from 10,000 paired
resamples, with CPU time as the primary clock.

| Clock | Stage | Astropy | Rastropy | Saved (95%) | Ratio (95%) | Decision |
|---|---|---:|---:|---:|---:|---|
| CPU | Experiment | 50.658 | 3.278 | 47.390 (47.137 to 48.087) | 15.49× (15.29 to 15.71) | Faster |
| CPU | Fitting | 47.788 | 0.416 | 47.375 (47.151 to 48.068) | 114.96× (113.87 to 116.76) | Faster |
| Elapsed | Experiment | 50.661 | 3.278 | 47.393 (47.139 to 48.090) | 15.49× (15.29 to 15.71) | Faster |
| Elapsed | Fitting | 47.791 | 0.416 | 47.378 (47.154 to 48.071) | 114.96× (113.87 to 116.77) | Faster |

Each round also includes an independent repeat per solver.
Both repeat intervals must stay within 0.95 to 1.05 for a ratio
to be reported. We kept every measured round.

| Clock | Stage | Astropy / repeat (95%) | Rastropy / repeat (95%) |
|---|---|---:|---:|
| CPU | Experiment | 0.98895 to 1.02436 | 0.98614 to 1.00111 |
| CPU | Fitting | 0.98797 to 1.02681 | 0.97783 to 0.99880 |
| Elapsed | Experiment | 0.98895 to 1.02437 | 0.98615 to 1.00112 |
| Elapsed | Fitting | 0.98797 to 1.02682 | 0.97778 to 0.99867 |

Median process peak memory was 153.3 MiB with Astropy and
158.8 MiB with Rastropy. Memory includes interpreter and
setup costs. [Every visit](visits.csv) includes the unscored warm-up
and both repeats. See the [timing journal](evidence/journal.jsonl).

The [decision rule](../record_checks.py) for faster requires a
paired ratio above 1.05 with its lower limit above 1, in addition
to stable repeats. The two repeat processes in each round serve as
controls. They do not double the number of independent rounds.
The intervals describe repeatability on one host.

## Where does the remaining time go?

| Clock | Library | Prepare signals | Fit | Select and count |
|---|---|---:|---:|---:|
| CPU | Astropy | 0.10% | 94.35% | 5.55% |
| CPU | Rastropy | 1.45% | 12.67% | 85.88% |
| Elapsed | Astropy | 0.10% | 94.35% | 5.55% |
| Elapsed | Rastropy | 1.45% | 12.67% | 85.88% |

Each percentage divides the sum of the corresponding stage times
by the sum of all eight primary runs for that library and clock.
Every run has three adjacent stages. These shares use totals because
medians do not generally add. With the Rust solver, the Python work
after fitting takes **85.9%** of CPU time.
It includes baseline estimation, peak selection and counting recoveries.
Accelerating fitting alone can no longer remove most of this cost.

[Raw run identifiers and hashes](record.json) · [Timing estimates](costs.json) ·
[Reproduction commands](README.md#verify-the-paired-experiment)
