# Cosmographic posterior sampling

The [official notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
generates simulated data for three lenses. Keep the 10,000 draws per distance,
seed 41, 100 walkers and both 100-step phases. This is an application test with
synthetic inputs. Each process uses the real likelihood and emcee sampler.

The [published hierArc 1.1.2](https://pypi.org/project/hierarc/1.1.2/)
accepts the notebook's sampler arguments. Its likelihood calls `logLikelihood`.
The [lenstronomy 1.14.1 KDE](https://github.com/lenstronomy/lenstronomy/blob/v1.14.1/lenstronomy/Cosmo/kde_likelihood.py)
provides `log_likelihood`. The original pair must raise `AttributeError`.
The distinct `--alias` experiment bridges that single method name on both
backends and removes the alias on exit. This follows the rename in the
[upstream fix](https://github.com/sibirrer/hierArc/commit/451825dead8ba26d60b5e1d319c92e67520c935a).
That newer revision also requires an extra sampler argument and SciPy below 1.14.

Run from the checkout root on Linux. Pick one available CPU and a new output
directory. The runner checks the notebook SHA-256 before executing any cell.
The uv lock replaces the install fallbacks, and Agg replaces inline plotting.
No notebook source is redistributed.

```bash
set -eu
project=docs/benchmarks/development264/lensing
out=$(mktemp -d)
cpu=2
url=https://raw.githubusercontent.com/lenstronomy/lenstronomy-tutorials/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9
curl -fLsS "$url/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb" -o "$out/lens.ipynb"
uv sync --locked --project "$project" --python 3.12
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 MPLBACKEND=Agg TZ=UTC SOURCE_DATE_EPOCH=1483228800
unset PYTHONPATH
run_lens() {
    taskset -c "$cpu" uv run --offline --locked --no-sync --project "$project" \
        python -B "$project/replay.py" "$out/lens.ipynb" "$@"
}
run_lens "$out/stock-original.json" --backend stock
run_lens "$out/stock-a.json" --backend stock --alias
```

Setup includes imports and seeding. The total starts before entering the
acceleration scope and includes mock generation, sampling, plotting, explicit
RGBA rendering and scope exit. Separate observation work after exit hashes
array contents in C order, captures layout and RNG state and reports
percentiles. The caught failure is a first-class outcome. Terminal diagnostics,
machine-dependent traceback paths and notebook display infrastructure are
outside this comparison. Only use the alias run for timing the complete chain.

For the candidate build a release wheel in the project environment. Install
its files into a separate target directory. Only scoped workers receive that
directory on their import path. Continue in the same shell.

```bash
uv sync --locked --python 3.12
uv run --locked --no-sync maturin build --release --locked \
    --out "$out/wheels" --interpreter "$PWD/.venv/bin/python"
uv pip install --no-deps --target "$out/package" "$out"/wheels/*.whl
export PYTHONPATH="$out/package"
run_lens "$out/reuse-original.json" --backend reuse
run_lens "$out/reuse-a.json" --backend reuse --alias
run_lens "$out/reuse-b.json" --backend reuse --alias
unset PYTHONPATH
run_lens "$out/stock-b.json" --backend stock --alias
uv run --locked --no-sync python -B "$project/compare.py" "$out"
```

The two adapted pairs run in opposite order. Compare stock against stock
and every adapted output against the first stock output. A changed source,
lock, runtime, mock, warning, output layout, hash, RNG state, error or
restoration outcome rejects the comparison. The runs share one host.
A pair of speed ratios describes these replays and cannot establish a
confidence bound. Model construction uses the
[unit conversion scope](../../../cosmology.md#repeated-model-construction).
No new Rust kernel or sampler algorithm is involved.

## Two complete adapted pairs

The [original failure](../raw/stock-original.json) and the
[scoped failure](../raw/reuse-original.json) matched on all captured
observations, including the exception, mock arrays and incomplete
output state. The adapted runs below matched each other on all
captured observations including the posterior and log probability
bytes, NumPy RNG state, empty warning lists and corner plot pixels.

| Execution order | Stock | Scoped | Ratio |
|---|---:|---:|---:|
| Stock then scoped | [679.756 s](../raw/stock-a.json) | [231.475 s](../raw/reuse-a.json) | 2.937× |
| Scoped then stock | [715.150 s](../raw/stock-b.json) | [237.812 s](../raw/reuse-b.json) | 3.007× |

Both scoped workers reported one CGS search and 17,939 hits. Each
returned a 10,000 × 2 chain and 10,000 log probabilities. KDE, the
redshift interpolator and emcee still run. These measurements cover
mock generation through rendered output, excluding imports and the
installation step. They share a host with other work pinned to separate
CPUs and lack a formal stability qualification. No project vote follows
from these adapted timings.

The [build manifest](../observations.json) records the implementation,
wheel, binary and worker digests. On Python 3.12, verify the published
records with `python -B -S docs/benchmarks/development264/lensing/compare.py docs/benchmarks/development264/raw`.
This command checks output consistency without redoing the science.
The tests do not establish equivalence for different random seeds, BLAS
implementations, lens populations, acceptance paths, intermediate
walker states or notebook displays.
