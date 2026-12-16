#!/usr/bin/env bash
# Run on Linux in a full Git clone. Use a new output directory per experiment.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
study=docs/benchmarks/development283
bash "$study/measure.sh" "$out" build
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=${CPU:-$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')}
export PYTHONPATH="$root:$root/docs/benchmarks/development278"
.venv/bin/python -B "$study/candidates.py" "${CACHE:-$out/data}" "$out/selected.npz"
cmp "$out/selected.json" "$study/targets.json"
taskset -c "$cpu" .venv/bin/python -B "$study/holdout.py" "$out"
