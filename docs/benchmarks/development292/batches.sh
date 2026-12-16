#!/usr/bin/env bash
# Reuse a finished timing slot's public inputs, interpreter, CPU and wheel.
set -euo pipefail
out=$(realpath "$1")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development292
unset PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONPATH="$out/site:$root" MPLCONFIGDIR="$out/mpl" GAMMAPY_DATA="${CRAB_INPUTS:-$out/inputs}"
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["info"]["affinity"][0])' "$out/measurements.json")
exec taskset -c "$cpu" "$study/consumer/.venv/bin/python" -sB "$study/scaling.py" "$out/packed"
