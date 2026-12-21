# What changes when you switch from Astropy to Rastropy?

The [interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/method_overview/compare.html)
shows the original call, the Rust path and the outcome of each search.
Save the HTML file and open it locally. It includes all measurements
needed to draw the chart. Use **CPU** or **Elapsed** to put every row on
one clock. Switch to **10 projects** for the broader workflow benchmark.

<picture>
  <source media="(max-width: 640px)" srcset="times-mobile.svg">
  <img src="times.svg" alt="For the same jobs, Astropy to Rastropy. Two ZTF eclipse searches improved 12.99× and 9.99×. WISE flares improved 4.42×, two million simulated light curves 107.35× and Kepler flares 223.03×.">
</picture>

The upper bar is the Astropy time. Both bars start at zero. Each pair
uses the same time scale, chosen separately for that row. The bars
compare actual runtimes. The speedup and its 95% bootstrap interval
come from the study's paired measurements.

| Search | Clock | Astropy | Rastropy | Speedup | 95% interval |
|---|---|---:|---:|---:|---:|
| [64 Gaia candidates in ZTF](../eclipse_budget/REPORT.md) | CPU | 407.47 min | 31.38 min | 12.99× | 12.21–13.53× |
| [33 known ZTF binaries](../bls_screen/REPORT.md) | CPU | 197.86 min | 19.81 min | 9.99× | 9.65–10.36× |
| [823 WISE flare hosts](../infrared_survey/REPORT.md) | elapsed | 920 ms | 208 ms | 4.42× | 4.42–4.43× |
| [2 million simulated curves](../sparse_dispatch/REPORT.md) | elapsed | 17.94 min | 10.04 s | 107.35× | 106.97–107.70× |
| [Kepler GJ 1243](../gaussian_pruning/REPORT.md) | CPU | 30.46 s | 138 ms | 223.03× | 219.84–226.87× |

The two ZTF rows sum paired one-CPU searches across multiple hosts.
The 64-object study starts with CSV input and ends with CSV output.
The binary study covers both period grids per star. The WISE and
Kepler studies include data preparation and writing results. The
simulated curves start as prepared arrays. Different scopes, machines
and builds can produce very different speedups on the same method.

## Try both paths on the same input

[Install the full preview with uv](../../../README.md#install-with-uv).
These small examples check the API and results. The times above come
from the linked studies on their full inputs.

### Bayesian Blocks

One import changes. Astropy and Rastropy both take timestamps, flux
and uncertainty and return the boundaries of the fitted intervals.

```python
import numpy as np
from astropy.stats import bayesian_blocks as original
from rastropy.stats import bayesian_blocks as fast

t = np.arange(12, dtype=float)
flux = np.array([1., 1., 1., 1., 1., 3., 3., 3., 1., 1., 1., 1.])
error = np.full(t.size, 0.1)
a = original(t, flux, error, fitness="measures", p0=0.05)
b = fast(t, flux, error, fitness="measures", p0=0.05)
np.testing.assert_array_equal(a, b, strict=True)
print(b)
```

Both flare searches agreed on their selected peaks. In the infrared
study, the fitting stage alone ran 80.48× faster. The file read and
visit preparation explain much of the smaller 4.42× whole-job gain.

### Box least squares

Keep the Astropy model and its `power` call. The context manager selects
the Rust search for supported inputs and restores Astropy on exit.

```python
import numpy as np
import rastropy as rt
from astropy.timeseries import BoxLeastSquares

t = np.sort(np.random.default_rng(42).uniform(0, 365, 600))
flux = np.where(t % 0.05 < 0.001, 0.8, 1.0)
model = BoxLeastSquares(t, flux)
periods = np.linspace(0.04, 0.06, 1001)
durations = [0.001]

a = model.power(periods, durations, method="fast")
with rt.accelerate_transit_search(workers=1) as scope:
    b = model.power(periods, durations, method="fast")

np.testing.assert_array_equal(a.power, b.power, strict=True)
print(b.period[b.power.argmax()], scope.accepted, scope.restored)
```

A matching periodogram can still miss the published period. Both
implementations' first maxima matched **5 of the 15** published periods
in the tested ranges. Another four had a tied maximum that matched.
[Explore the original light curves](../keller_sample/README.md).

## Which numbers count toward 100×?

The five searches show what specific calls can do on selected data.
The [ten projects](../../workflow-timings.md) form a separate,
equal-weight benchmark. The three-lens cosmology notebook is the one
project to clear 100×. The corrected Astroplan example and partial
spectral-cube example stay in that denominator and cannot qualify.
No estimate of how frequently astronomers run each task is available.

## Verify the comparison

[The numbers](records.json) include both clocks, control intervals and
source revisions. [The reader](records.py) uses the original study
estimators and [the project ledger](../../workflow-notes/project-results.json).
The ZTF ratios divide totals. The other studies use medians of paired
ratios, so dividing the displayed times can yield a different value.
Intervals measure variation in those experiments. Agreement on observed
data gives empirical evidence for those inputs only.

From a [locked checkout](../../../README.md#install-with-uv) with the
project dependencies, run

```sh
uv run --locked --no-sync python -m docs.benchmarks.method_overview.charts --check
uv run --locked --no-sync python -m docs.benchmarks.method_overview.charts --check --refresh
```

The second command rebuilds all 15 estimates from the archived records.
In a full clone, `--git` also checks the measured sources for the five
searches. None of these commands retimes a benchmark.
