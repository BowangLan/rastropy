# What happens when the eclipse search uses measured errors?

For the same 33 ZTF binaries and **428,950,215 periods** per search,
Rastropy cut the CPU time for weighted likelihood from **210.71 to
23.40 minutes**. With the depth signal-to-noise (SNR) score the time
fell from **376.50 to 23.20 minutes**. Astropy and Rastropy agreed
on every defined output for the same settings.

<picture>
  <source media="(max-width: 640px)" srcset="likelihood-mobile.svg">
  <img src="likelihood.svg" alt="Weighted likelihood. Astropy took 210.71 CPU minutes, earlier Rust 36.63 and Rastropy 23.40.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="snr-mobile.svg">
  <img src="snr.svg" alt="Weighted depth signal-to-noise. Astropy took 376.50 CPU minutes, earlier Rust 39.74 and Rastropy 23.20.">
</picture>

| Same weighted call | Faster than Astropy | Faster than earlier Rust |
|---|---:|---:|
| [Likelihood](LIKELIHOOD.md) | **9.00×** [8.65–9.35] | 1.57× [1.51–1.63] |
| [Depth SNR](SNR.md) | **16.23×** [15.48–16.94] | 1.71× [1.64–1.79] |

Each row compares implementations of one score, including reading,
preparation, grids and candidate extraction. Each search used one
CPU per process. The totals span five Linux x86-64 runners per row.
Brackets give paired 95% bootstrap intervals for ratios of total CPU
time, resampling whole stars within each runner. Every CPU repeat
control passed the [predefined stability check](METHOD.md).
[Earlier Rust](https://github.com/BowangLan/rastropy/tree/5706ec9e4e8d7a92a0aa374beca22709f4fe7e44)
predates the [weighted filter](PROOF.md). Both Rust builds use the
same Astropy 7.2.4 public method inside a scope.

## Which known eclipses still match?

Giving each observation the same weight recovered five published
periods with likelihood and six with depth SNR. With the reported
errors, the counts fell to **one and three**. No new direct matches
appeared among the 15 Keller Table 1 systems in range. Each match
requires the first maximum to be within one frequency step of the
published value. The cut is applied before any candidate screening.
The sample was selected for known variability.

<picture>
  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">
  <img src="recovery.svg" alt="For 15 known systems, likelihood matches fall from five to one, depth SNR matches from six to three. J1758+7642 matches under all four settings. Later equal maxima count separately.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/weighted_bls/compare.html)
and open it locally. Pick a star, change the score and follow one
observation between two folded light curves. The timing tab compares
Astropy and both Rust implementations for that score.

### Where did the matches go?

After seeing the results we [refit each competing period](crossover.py)
with both weight choices, allowing the phase and duration to change.
For each of the five systems that lost a match, points in the original
eclipse had larger median errors than points outside it. They received
a smaller share of the total weight than their share of the point count.

| Lost match | Score | Points in the original box | Share of points | Share of inverse variance | New box as a fraction of a cycle |
|---|---|---:|---:|---:|---:|
| J1637+4917 | Both | 11 | 1.23% | 0.62% | 2.34% |
| J1747+5529 | Likelihood / SNR | 28 | 2.68% | 0.48% | 78.34% / 78.23% |
| J1513+7037 | SNR | 10 | 2.30% | 0.37% | 77.53% |
| J2219+5628 | Likelihood | 16 | 2.00% | 1.27% | 70.09% |
| J1724+6044 | Likelihood | 7 | 0.81% | 0.32% | 76.42% |

For **J1637+4917** the winning frequency moved four grid steps. With
the reported errors, refitting the old period still gave **98.40%**
of the best likelihood score and **99.37%** of the best depth SNR.
For the other four systems, the new winner covered over 70% of the
cycle and failed the duration cut. The search stops at the first
maximum, so rejecting a long box does not restore a shorter one.

This diagnostic uses the [phase bins that score the box](BOXES.md).
Astropy's geometric `transit_mask` can differ at an edge. The two
definitions selected different observations for 6 of the 33 overall
weighted likelihood winners and 2 of the weighted SNR winners.
Rastropy reproduced both observables. Brightness and reported errors
can be related. This comparison on selected stars cannot establish a
noise model or predict the yield for new stars.

## Try the same call

Each exposure comes with a reported error. To give precise points
more weight, pass those errors to `BoxLeastSquares`. Astropy prepares
the same inverse variances for either search.

```python
import numpy as np
from astropy.timeseries import BoxLeastSquares
from rastropy import accelerate_transit_search

t = np.arange(64, dtype=float) / 8
flux = np.where(t % 1 == 0, -0.03, 0.0)
error = np.linspace(0.01, 0.02, len(t))
periods = np.linspace(0.7, 1.3, 601)
durations = np.array([0.10, 0.12, 0.14, 0.16])
model = BoxLeastSquares(t, flux, dy=error)

original = model.power(periods, durations, objective="snr")
with accelerate_transit_search(workers=1) as scope:
    fast = model.power(periods, durations, objective="snr")

assert scope.restored and scope.accepted == 1
assert original.objective == fast.objective
for key in original.keys() - {"objective"}:
    assert original[key].tobytes() == fast[key].tobytes()
print(fast.period[np.argmax(fast.power)])
```

This small example uses a [source build](../../../README.md#install-with-uv).
The [proof](PROOF.md) explains which windows can safely be skipped,
what still uses binary64, and which assumptions remain.
See [why five fitted points can give a four-point mask](BOXES.md)
and which four ZTF systems showed a difference.

## Verify the results

The [ten runner logs](https://github.com/BowangLan/rastropy/actions/runs/50746882260)
cover 396 visits, including independent repeats for each implementation.
Each accelerated pass used Rust for all 66 grids per score. There were
no undefined trials. We checked output byte hashes, shapes, strides,
warnings, input and model state, scope restoration, tied peaks and
decisions. A second check reconstructed the period arrays and refit
all 154 band maxima, including ties, with stock Astropy. The
[numerical argument](PROOF.md) applies to skipping windows under its
stated assumptions. The full-search comparison is empirical.

| Records | Contents |
|---|---|
| [periods.csv](periods.csv) | Every published label and fit, including alternatives |
| [boxes.csv](boxes.csv) | Both band winners, fitted weight and geometric mask |
| [crossover.csv](crossover.csv) | Each winning period and a refit of the competing period under the same weights |
| [visits.csv](visits.csv) | Per-process clocks, routes, memory and output fingerprints |
| [journals.json](journals.json) | SHA-256 of the ten original journals |

Use the [locked source environment](../../../README.md#install-with-uv)
on Linux x86-64. With full Git history the following checks all recorded
inputs and reports. It refits the saved solutions, without repeating
the entire search.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.weighted_bls.charts --check --git --grids --refit
uv run --locked --no-sync python -m pytest -q tests/test_weighted_study.py tests/test_weighted_results.py
```

## Repeat the search

The [protocol](METHOD.md) separates the scientific effect of `dy`
from the computational cost of the new filter. Read the [original
observations and provenance](../keller_sample/README.md) and the
[definition of the two scores](../bls_objective/METHOD.md) before
interpreting a change in the top period.

For a small rehearsal use a clean Linux x86-64 checkout with the full
Git history, AVX2 and FMA, uv 0.13.13 and Rust 1.100.1. From the
[measured revision](https://github.com/BowangLan/rastropy/tree/826c8878dc2a53ab13af576a33272e28b7d06530)
and its [measurement workflow](../../../.github/workflows/weighted-bls.yml),
choose a new destination for each command.

```sh
bash docs/benchmarks/weighted_bls/measure.sh /tmp/weighted-check-l likelihood 0 practice
bash docs/benchmarks/weighted_bls/measure.sh /tmp/weighted-check-s snr 0 practice
```

For a full comparison replace `practice` with `full` and run both
objectives for each shard 0 through 4. The [runner](run.py)
and [worker](worker.py) retain per-visit clocks, machine and binary
identities, route decisions and [checks on the returned values](study.py).
A complete run can take many hours and several GiB of memory.
