# Finding changes in Kepler-69 brightness

Reading 17 light curves, fitting Gaussian Bayesian Blocks and writing
the boundaries took **149 ms with Rastropy and 20.22 s with Astropy**.
The median paired gain was **135.69×**, with a 95% bootstrap interval
of 132.35–136.14×. Both runs use ordinary Astropy imports. The speedup
varies with the series and the number of candidates that can be pruned.

| Quarters | Retained observations | FITS to ECSV | Segmentation alone |
|---:|---:|---:|---:|
| 2 | 5,123 | 27.12× | 161.25× |
| 5 | 16,554 | 60.98× | 260.16× |
| 17 | 58,938 | 135.69× | 489.86× |

The smaller jobs spend most of their accelerated time outside segmentation.
For the full series the reference examines 1,736,873,391 candidate intervals.
Rastropy can rule out future starts while keeping Astropy's reverse
summation order. Its worst-case running time is still quadratic. On
the main run both versions produced 328 edges and an identical 327-row
ECSV file. All 117 timed and warmup operations agreed on the checked
arrays and exported bytes. The paired stock comparisons met the
preset 5% stability test at every size.

[All times and intervals](REPORT.md) · [Interactive comparison](results.html) ·
[Timing protocol](METHOD.md) · [Proof obligations](PROOF.md) ·
[Supported inputs](../../robust-statistics.md#flux-measurements-with-uncertainties)

## Run the example

From a clone on Linux x86-64 with uv, a Rust toolchain and curl, fetch
the [hash-checked Kepler files](../../../benchmarks/kepler_clipping.py)
from MAST. Use a new output path.

```sh
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python docs/benchmarks/development272/kepler_inputs.py
export KEPLER_DIR=docs/benchmarks/development209/raw/kepler69-acquisition209/mastDownload/Kepler/kplr008692861_lc_Q011111111111111111
uv run --locked --no-sync python -m rastropy --scope bayesian-blocks --audit examples/kepler_blocks.py "$KEPLER_DIR" edges.ecsv
```

The [example](../../../examples/kepler_blocks.py) uses the target from
[MAST's Kepler tutorial](https://spacetelescope.github.io/mast_notebooks/notebooks/Kepler/identifying_transiting_planet_signals/identifying_transiting_planet_signals.html).
It looks for changes in differential flux under
[Astropy's Gaussian measurement model](https://docs.astropy.org/en/stable/api/astropy.stats.bayesian_blocks.html).
The [Lightkurve notebook](https://lightkurve.github.io/lightkurve/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.html)
searches for periodic transits. The three data sizes here overlap and
contribute no additional [project votes](../../workflow-mix.md).
A fitted boundary is not evidence of a planet. The normalization,
quality cuts and handling of gaps are specific to this workload.

## Check the published evidence

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/49935347348)
ran at [d62c430](https://github.com/BowangLan/rastropy/commit/d62c430ec914e70f6f56412c11d8b04f63e70b73)
on single logical CPUs. The [manifest](manifest.json) includes the
SHA-256 digests emitted by the jobs and the measured source hashes.
The shared Rust registration file is pinned to that revision.
The expected series, edge and ECSV hashes also matched independent
local runs of stock Astropy on the same files. Each job's RSS is
cumulative. Wall time excludes downloads, interpreter startup and
imports. No inference extends these timings to other machines or stars.

After installing the locked dependencies, verify the published records
and rebuild the table without obtaining any telescope data.

```sh
study=docs/benchmarks/development293
uv run --locked --no-sync python "$study/verify.py"
uv run --locked --no-sync python "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --locked --no-sync python "$study/qualify.py" | cmp - "$study/limits.txt"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
uv run --locked --no-sync python -m pytest tests/test_measure_blocks.py -q
```

The verifier checks raw hashes, every arm, timings, scientific states
and published chart data. Its negative tests reject 36 changes to the
records. The [boundary checks](PROOF.md#independent-checks) include
two million alternating points. The [solver](prove.py) verifies three
algebraic implications. Full floating-point and Python equivalence
remain conditional on the assumptions in the proof document.

## Collect new timings

Use a fresh destination. A smoke run checks one quarter and makes no
speed claim. Repetition of the largest stock search can take many
minutes. Keep the machine idle during the measurements.

```sh
study=docs/benchmarks/development293
out=$(mktemp -d)
for tier in smoke medium large super; do
    bash "$study/measure.sh" "$tier" "$out/$tier.json"
done
uv run --locked --no-sync python "$study/analysis.py" --folder "$out"
```

The [driver](run.py) checks each result during collection. The offline
verifier is dedicated to the original records. A new run has its own
revision, clocks and input checks.
