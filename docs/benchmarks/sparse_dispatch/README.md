# Screening two million short light curves

Screening took **17 min 56 s with Astropy and 10.04 s with Rastropy**
on one CPU. All three implementations produced the same 7,338,268
Bayesian Blocks boundaries, the same detections and the same misses.
The 107.35× result is specific to **simulated** brightness measurements
on prepared arrays. It excludes loading exposures, preparing visits
and writing a catalog.

<picture>
  <source media="(max-width: 640px)" srcset="screening-mobile.svg">
  <img src="screening.svg" alt="Astropy vs. Rastropy, screening 16,000, 200,000 and 2,000,000 simulated light curves. Paired speedups of 117.88×, 132.03× and 107.35×. Both methods recovered 41.2% of flashes, 83.1% of plateaus and 74.1% of dips at four times the median visit error.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/sparse_dispatch/compare.html)
and open it locally. Select the number of visits, compare the two
Rastropy versions alone or switch between elapsed and CPU time.
Change the signal amplitude to see how recovery varies.

[All measurements and repeat checks](REPORT.md) ·
[Protocol fixed before timing](METHOD.md) ·
[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50680292237) ·
[Original experiment and credits](../variability/README.md)

## What changed?

`astropy.stats.bayesian_blocks` fits a piecewise constant model
to each light curve. With only 8–22 visits, checking the type,
runtime, model and scope can take longer than the Rust calculation.
The [new dispatcher](../../../src/rastropy/stats/_events.py) does
the live checks with direct identity comparisons and hands common
contiguous arrays to the short-series kernel sooner. It still rejects
changed bindings and unsupported inputs. The two Rastropy versions
in this comparison used **the same compiled Rust extension**.

```python
from astropy.stats import bayesian_blocks as original
from rastropy.stats import bayesian_blocks as fast
from examples.neowise_blocks import prior, visits
from examples.sparse_survey import detect, fit, simulate
import numpy as np

template = visits("docs/benchmarks/variability/neowise.csv")
t, y, error, *_ = simulate(template, n=16, size=400, draw=1)

# Same visit times, measurements, standard errors and change-point prior.
a = original(t, y[0], error, fitness="measures", ncp_prior=prior(len(t)))
b = fast(t, y[0], error, fitness="measures", ncp_prior=prior(len(t)))
np.testing.assert_array_equal(a, b)

# The timed workflow also screens the returned intervals.
edges = fit(t, y, error, blocks=fast)
events = detect(t, y, error, edges)
```

[See the screening code](../../../examples/sparse_survey.py) ·
[Check dispatch in your own script](../../scripts.md#why-did-astropy-handle-this-call) ·
[What the correctness argument assumes](../variability/PROOF.md)

## How much time did the checks save?

| Two million curves | Astropy | Earlier Rastropy | Rastropy |
|---|---:|---:|---:|
| Fit only, elapsed | 1,075.53 s | 14.88 s | 9.43 s |
| Fit and detect, elapsed | 1,076.28 s | 15.51 s | 10.04 s |
| Fit and detect, CPU | 1,076.15 s | 15.51 s | 10.04 s |
| Peak process memory including validation | 86.2 MiB | 87.7 MiB | 87.5 MiB |

On the same host and same inputs, the change saved about **5.47 s**
over the earlier dispatcher. The paired speedup was 1.54×
(95% interval 1.54–1.55×). Against stock Astropy it was **107.35×**
(106.97–107.70×). Each factor uses the median of 100 matched ratios.
The table sums the unrounded times of one process per method.
Independent repeats checked all three implementations.

The combined factor across lengths hides a large difference. Against Astropy,
the paired factors were **60.83× with eight visits** and **141.41×
with 22 visits**. Both data sets contained 400,000 objects. The
200,000-source run on a different host passed the Astropy comparison
but failed a repeat check for the earlier dispatcher. We withhold
that comparison. The [original 81.60× run](../variability/README.md)
also used a different host. Comparing factors across hosts would
confound the code change with the machine.

## What did both methods miss?

One NEOWISE galaxy supplied the visit times and relative errors.
Each simulated light curve had independent Gaussian noise and a known
zero level. The detector flagged a fitted subinterval at least four
formal errors from zero. Recovery also required the right sign and
at least half the union of the true and detected visit indices in
common. At four times the median visit error, out of 100,000 signals
of each type, both recovered 41,227 one-visit flashes, 83,096
three-visit bright intervals and 74,058 two-visit dips.

Both split 172,735 of 500,000 noise-only curves but flagged just 1,537
of them. The simulation places signals at observed visits. Events that
fall between visits, correlated errors and unknown baselines could
change these outcomes. See the [observed flare comparison](../gaussian_pruning/README.md)
and the [two-band WISE results](../infrared_survey/README.md). Including
the measured exposure preparation, detection and output gave a 4.42×
gain on 823 known hosts.

## Verify the results

From a full repository clone on the pinned Linux platform, install
the [locked project](../../../README.md#install-with-uv) and run

```sh
uv run --locked --no-sync pytest -q tests/test_sparse_dispatch_results.py tests/test_block_bindings.py
uv run --locked --no-sync python -m docs.benchmarks.sparse_dispatch.charts --check --git
uv run --locked --no-sync python -m docs.benchmarks.sparse_dispatch.verify --solve
```

The first two checks recompute the factors, verify both source revisions
and compare the images and interactive file with the underlying records.
The last command regenerates every draw and checks the installed Rust
fit against the archived Astropy and detection digests. See
[the launcher](METHOD.md#reproduce) to run all six processes at the
[measured revision](https://github.com/BowangLan/rastropy/tree/282d7c7ab518daa4b544e36a3b1893454c7a4a98).
These observations do not establish universal speed or equivalence
outside the tested runtime and input conditions.
