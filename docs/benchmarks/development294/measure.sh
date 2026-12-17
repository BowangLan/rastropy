#!/usr/bin/env bash
set -euo pipefail
study=docs/benchmarks/development294
tier=${1:?expected smoke, medium, large or super}
folder=${2:?expected a directory for HESS data and the JSON record}
mkdir -p "$folder"
export PYTHONPATH="$PWD" PYTHONHASHSEED=0 TZ=UTC
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
if [[ -z "${KEPLER_DIR:-}" ]]; then
    uv run --locked --no-sync python -B docs/benchmarks/development272/kepler_inputs.py
    KEPLER_DIR=docs/benchmarks/development209/raw/kepler69-acquisition209/mastDownload/Kepler/kplr008692861_lc_Q011111111111111111
fi
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" uv run --locked --no-sync python -B "$study/run.py" "$KEPLER_DIR" "$folder" "$tier" "$folder/$tier.json"
