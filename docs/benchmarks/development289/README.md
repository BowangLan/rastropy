# Cosmography and lens posterior density

The [original three-lens notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
took a median **186.12 seconds with stock packages and 15.55 seconds
with five Rastropy scopes**. That includes the simulated inputs,
posterior sampling and figure rendering. The paired median speedup
was **11.917×** with a 95% bootstrap interval of 11.627–12.175×.
The independent stock comparison was stable at 1.009×
(0.996–1.046×). The four previous scopes took 23.85 seconds on the
same runner. Adding the posterior density scope gave another **1.529×**
(1.519–1.547×).

All 36 notebook processes reproduced the stock mock data, 10,000
posterior draws and log probabilities, reported percentiles, final
random state, plot pixels, labels and warnings. The four unscored
workers also matched every recorded grid and the trace digest for
53,817 ordered distance and likelihood triples. Rust prepared three
lens sample sets and reused their transformations 53,814 times.
The stock output agrees with the [preceding distance study](../development281/README.md#reproducibility-across-machines).
Full internal state equivalence remains open.

The [paired timings](REPORT.md) and [interactive comparison](results.html)
show complete and nested times, including both stock runs. Eight
balanced rounds follow one audit round. Each visit starts a fresh
interpreter. The four configurations use the same input on the same
runner within each task. The timing excludes interpreter startup,
imports, downloads and validation. The [frozen method](METHOD.md)
specifies clocks, observations, intervals and decision thresholds.

## What the new scope does

The three-lens sampler repeatedly evaluates the same three
two-dimensional Gaussian kernel density estimates. The samples and
the fitted covariance factors stay unchanged. SciPy normally solves
a triangular system for all samples on every evaluation. The new
[scope](../../cosmology.md#repeated-distance-likelihoods) checks
both inputs byte for byte, reuses the transformed samples and sums
the weighted density in Rust. Each new distance prediction still
gets its own triangular solve and its own log likelihood.

The timing study uses [ac5563d](https://github.com/BowangLan/rastropy/commit/ac5563dd2fc2c00a857715f9e856058a0d292395)
with the [1.14.0 consumer](../development275/consumer/pyproject.toml).
The [later compatibility change](https://github.com/BowangLan/rastropy/commit/470482aa77439f4451668f054623e3c3e2382136)
also accepts the new method name in 1.14.1 and a second numerical
profile. The [installed-package replays](NUMERICS.md) for those
profiles carry no timing claims.

For scripts using the same methods as the original notebook with
the locked dependencies, the equivalent launcher is

```sh
uv run python -m rastropy --scope flat-models --scope hubble-scales \
  --scope lensing --scope lensing-distances --scope lensing-kde --audit script.py
```

## Observed systems

The [runnable example](../../scripts.md#two-distances-from-a-lens-posterior)
reads a complete public distance chain, fits the density and evaluates
32 predictions. All three end-to-end stock controls were stable.
The intervals for the incremental improvement over the previous
configuration also excluded equal time.

| Lens | Samples | Stock → current | Stock/current | Previous/current |
|---|---:|---:|---:|---:|
| J1206 | 67,570 | 445.68 → 90.23 ms | 4.924× | 1.329× |
| RXJ1131 | 500,000 | 581.66 → 187.91 ms | 2.986× | 1.726× |
| PG 1115 | 3,626,960 | 3.690 → 1.902 s | 1.938× | 1.765× |

Each system used a different runner. Comparing rows cannot isolate
the effect of size. For PG 1115 the peak observed worker RSS rose
from 491.8 to 500.0 MiB. The RXJ1131 computation-only result remains
inconclusive because the stock control interval reached 1.055×,
above the prespecified 1.05× limit. That check applies to the nested
clock. The complete read-through-result comparison had an upper
control limit of 1.049×.

The three diagnostic scans do not reproduce the collaboration's
cosmological inference. They add no project votes. Only the complete
notebook contributes to the [ten-project mix](../../workflow-mix.md).
The new scope changes a downstream lenstronomy calculation, so the
combined gains include work outside Astropy.

## Evidence and limits

* The [parity argument](PROOF.md) distinguishes 32 checked local
  implications from assumptions about solves, libm and binary64
  execution. It covers alias edits, cache lifetime, density underflow,
  guards, exception propagation and limits of the comparison.
* The [independent numerical calculation](science.py) agreed within
  4.19 × 10⁻¹¹ Mpc for distances and 7.54 × 10⁻¹³ for log densities.
  The comparison with stock uses exact output bytes on the same host.
* The [stock sensitivity check](NUMERICS.md#what-changed) reproduced
  both observed sets of grid digests by changing numerical library
  settings. A cross-machine log density difference can reach twelve
  binary64 steps even between two unmodified reference processes.
* The [archive verifier](verify.py) checks digests, build and source
  identities, dependencies, process order, dispatch, observations and
  timing boundaries. It also rejects 56 deliberately altered records.
  Hashes authenticate content against the retained pins. They do not
  prove that the operating system or the original recorder was correct.

| Run | Raw observations | Public job |
|---|---|---|
| Notebook | [36 visits](notebook.json) | [153687460892](https://github.com/BowangLan/rastropy/actions/runs/49872859010/job/153687460892) |
| J1206 | [36 visits](medium.json) | [153687461046](https://github.com/BowangLan/rastropy/actions/runs/49872859010/job/153687461046) |
| RXJ1131 | [36 visits](large.json) | [153687460961](https://github.com/BowangLan/rastropy/actions/runs/49872859010/job/153687460961) |
| PG 1115 | [36 visits](super.json) | [153687460267](https://github.com/BowangLan/rastropy/actions/runs/49872859010/job/153687460267) |

## Reproduce

Verify the published records on a clean checkout without downloading
the scientific inputs. Use uv and Node.js.

```sh
study=docs/benchmarks/development289
uv sync --locked --python 3.12 --no-install-project
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/check_numerics.py"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
```

To run fresh measurements on Linux x86-64, use a clean checkout
with Rust, a C compiler, curl and unzip. The driver downloads and
checks the input for each case, builds a release wheel and saves
individual observations before combining them. Run the notebook
last because its reference processes can take more than an hour in
total. The report also accepts a subset of completed tasks. Use the
measured revision in a separate checkout when reproducing that build.
Keep the reporting tools here and use the same revision for all
fresh tasks.

```sh
study=docs/benchmarks/development289
out=$(mktemp -d)
for task in medium large super notebook; do
  bash "$study/measure.sh" "$task" "$out/$task"
done
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/report.py" --fresh "$out"
```
