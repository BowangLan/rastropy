#!/usr/bin/env bash
# Reference-only sensitivity experiment. Do not build or import Rastropy.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development281
profile=docs/benchmarks/development275/consumer
out=$(realpath -m "$1")
mkdir -p "$out"
unset PYTHONPATH PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT OPENBLAS_CORETYPE NPY_DISABLE_CPU_FEATURES
export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800 TZ=UTC PYTHONHASHSEED=0 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --project "$profile" --python 3.12.16
url=https://raw.githubusercontent.com/lenstronomy/lenstronomy-tutorials/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9
url="$url/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb"
curl --proto '=https' -fLsS --retry 3 --max-time 600 "$url" -o "$out/lens.ipynb"
export PYTHONPATH="$root"
taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/blas_probe.py" "$out"
