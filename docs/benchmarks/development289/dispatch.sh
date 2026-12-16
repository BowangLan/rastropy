#!/usr/bin/env bash
# Original packages only. Use the installed wheels' own defaults as upper limits.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development289
profile=docs/benchmarks/development275/consumer
out=$(realpath -m "$1")
mkdir -p "$out"
unset PYTHONPATH PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT OPENBLAS_CORETYPE NPY_DISABLE_CPU_FEATURES
export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800 TZ=UTC PYTHONHASHSEED=0 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --project "$profile" --python 3.12.16
export PYTHONPATH="$root"
for task in medium large super; do
    read -r url name expected < <("$profile/.venv/bin/python" -B "$study/study.py" "$task")
    if [[ ! -f "$out/$name" ]]; then
        curl --proto '=https' -fLsS --retry 3 --max-time 600 "$url" -o "$out/$name"
    fi
    echo "$expected  $out/$name" | sha256sum --check
done
taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/dispatch.py" "$out"
