#!/usr/bin/env bash
# Run from the checkout root with a fresh output directory and one CPU.
set -euo pipefail
file=$1
install=$2
output=$3
cpu=$4
study=docs/benchmarks/development276
mkdir "$output"
unset RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 MPLBACKEND=Agg TZ=UTC SOURCE_DATE_EPOCH=1483228800
export PYTHONPATH="$install:$PWD"
for size in medium large super; do
  for kind in events list tuple array; do
    label="$size-$kind"
    date -u
    echo "$label"
    taskset -c "$cpu" uv run --offline --locked --no-sync python -B "$study/fermi.py" \
      "$file" "$size" "$kind" "$output/$label.json" > "$output/$label.log" 2>&1 || {
        tail -20 "$output/$label.log"
        exit 1
      }
    tail -1 "$output/$label.log"
  done
done
date -u
