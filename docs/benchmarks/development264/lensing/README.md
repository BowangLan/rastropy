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
