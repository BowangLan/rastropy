# How long does one very long light curve take?

Fitting **one million simulated observations** and checking the result
took a median **4 h 32 min of CPU time with Astropy** and **911 ms with
the Rastropy import**. All three implementations found the same four
boundaries. Each included 178 of the 180 dimmed measurements.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="Median CPU time to generate, fit and check one curve. At 100,000 observations Astropy took 98.5 seconds, direct Rastropy 57.2 ms and the scope 62.2 ms. At one million they took 4 h 32 min, 911 ms and 654 ms. Repeat checks failed at both sizes.">
</picture>

**Why no speedup ratio?** All measured Rust runs finished sooner,
but the repeat checks failed. The three million-point Astropy times
ranged from 4 h 20 min to 5 h 49 min. Direct Rastropy ranged from
686 ms to 1.49 s. The scope ranged from 632 to 711 ms. The
[timing plan](METHOD.md#what-counts-as-a-speedup) requires a spread
of at most 5% for each implementation. The same development machine
also ran other checks on separate CPUs. These observations do not
establish which way of calling Rastropy will be faster.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/long_curve/compare.html)
and open it locally to switch clocks, inspect each round and compare
the fitted dip to the injected one. [Every time and range](REPORT.md) ·
[Raw timings](visits.csv) · [All comparisons](estimates.csv)

## What was timed?

Each call fits the entire curve with the same prior and reported
uncertainties. The full procedure starts with generating the arrays
and ends with checking the output. Imports and startup are excluded.
The maximum resident memory at one million points was 183.4 MiB for
Astropy, 151.3 MiB with the direct import and 151.4 MiB with the
scope. These are peaks for the whole worker.

The [Rust algorithm](../gaussian_pruning/PROOF.md) can rule out many
possible block starts on these data. The amount of work depends on
the observations. Other populations can behave differently. See the
[population study](../populations/README.md) and the separate
[two-million-curve search](../sparse_dispatch/README.md) on short records.

[Timing plan](METHOD.md) · [Unmodified reference](../gaussian_pruning/million.py)
· [100,000 samples](../gaussian_pruning/pilot.json) · [1,000,000 samples](../gaussian_pruning/million.json)

```python
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
import rastropy

# Each line fits the same times, measurements and uncertainties.
stock = bayesian_blocks(t, x, sigma, fitness="measures", p0=0.05)
direct = fast_blocks(t, x, sigma, fitness="measures", p0=0.05)
with rastropy.accelerate_bayesian_blocks():
    scoped = bayesian_blocks(t, x, sigma, fitness="measures", p0=0.05)
```

## Reproduce the experiment

Check the [27 recorded visits](visits.jsonl) without spending hours
in the stock solver. The first command needs the measured revision
in Git. Omit `--git` if the checkout is shallow.

```sh
uv run --locked --no-sync python -m docs.benchmarks.long_curve.charts --check --git
uv run --locked --no-sync python -m pytest -q tests/test_long_curve*.py
```

To verify just the two output records in a supported checkout,
[replay the accelerated calls](../gaussian_pruning/README.md#does-the-same-solver-work-on-one-million-observations).
The full comparison ran for about 15½ hours. The workflow below uses
the [measured Linux x86-64 preview](../../releases/preview-20261221-b6811fd/builds.json)
and standard CPython 3.12.16. Run it in a checkout
of the benchmark sources. Use a CPU in the current affinity mask.

```sh
out=$(mktemp -d)
base=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd
wheel=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
uv venv --python 3.12.16 "$out/env"
py="$out/env/bin/python"
uv pip install --python "$py" --only-binary :all: -r "$base/timeseries.txt"
curl -fsSL "$base/$wheel" -o "$out/$wheel"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
script=docs/benchmarks/long_curve/measure.sh
bash "$script" "$out/$wheel" "$py" "$cpu" "$out/small.jsonl" --practice
```

The practice job uses 2,000 points to check all three paths. It supplies
no comparison data. For the full run, keep the same shell environment
and choose a new output file.

```sh
bash "$script" "$out/$wheel" "$py" "$cpu" "$out/all.jsonl"
```

The [driver](run.py) preserves each result and its timestamps in
execution order. The [worker](worker.py) checks release files, native
dispatch and restoration. An incomplete run lacks the final digest
and cannot supply a published speedup. The complete plan calls for
six rounds of the 100,000-point curve and three of the million-point
curve. The earlier development timings are excluded.

The [offline verifier](verify.py) checks the original nine input
files, host, installed build, exact observations and visit order.
It can check a prefix of the measured journal. The [analysis](analysis.py)
requires a final record with all 27 visits. [Boundary tests](../../../tests/test_long_curve_costs.py)
exercise incomplete records and both sides of the 5% rule using
integer nanoseconds. The [result tests](../../../tests/test_long_curve_results.py)
check the journal, raw values and charts.
