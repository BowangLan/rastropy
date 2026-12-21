#!/usr/bin/env bash
# Use the published Linux wheel, the matching interpreter and an absolute CPU number.
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
file=$(realpath "$1")
py=$2
cpu=$3
dest=$(realpath -m "$4")
shift 4
unset PYTHONOPTIMIZE PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONPATH="$repo" PYTHONHASHSEED=0 TZ=UTC
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
exec taskset -c "$cpu" "$py" -BPs -m docs.benchmarks.long_curve.run "$file" "$dest" "$@"
