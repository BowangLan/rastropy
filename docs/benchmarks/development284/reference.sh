#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
study=docs/benchmarks/development284
profile=docs/benchmarks/development267/consumer
out=$(realpath -m "$1")
mkdir -p "$out"
unset PYTHONPATH OPENBLAS_CORETYPE NPY_DISABLE_CPU_FEATURES UV_PROJECT_ENVIRONMENT
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800 PYTHONHASHSEED=0
uv sync --locked --project "$profile" --python 3.12.16
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
curl --proto '=https' -fsSL --retry 2 \
  https://raw.githubusercontent.com/astropy/ccdproc/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst \
  -o "$out/reduction_toolbox.rst"
export PYTHONPATH="$PWD"
taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/reference.py" "$out"
