#!/usr/bin/env bash
# From the checkout root. Set CPU and WISE_FILE to reuse an existing input.
set -euo pipefail
study=$(cd "$(dirname "$0")" && pwd)
cd "$(git rev-parse --show-toplevel)"
[[ -z "$(git status --porcelain)" ]] || { echo "Use a clean checkout"; exit 1; }
unset PYTHONPATH UV_PROJECT_ENVIRONMENT PYO3_PYTHON
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0
export MPLBACKEND=Agg TZ=UTC SOURCE_DATE_EPOCH=1483228800
mkdir -p benchmark-results
out=$(mktemp -d "$PWD/benchmark-results/lunar-XXXXXXXX")
echo "Run directory $out"
uv sync --python 3.12 --locked
file=${WISE_FILE:-"$out/neowise-y1-k5-0.parquet"}
if [[ ! -f "$file" ]]; then
    curl -fLsS 'https://nasa-irsa-wise.s3.us-west-2.amazonaws.com/wise/neowiser/catalogs/p1bs_psd/healpix_k5/year1/neowiser-healpix_k5-year1.parquet/healpix_k0=0/healpix_k5=0/part0.snappy.parquet' -o "$file"
fi
echo "7784502c65d081324991a1e26a0d353c90f711590a32754d3d5e39d24af77ffb  $file" | sha256sum -c -
uv run --no-sync --locked maturin build --locked --release --out "$out/wheels" --interpreter "$PWD/.venv/bin/python"
uv pip install --no-deps --target "$out/install" "$out"/wheels/*.whl
export UV_PROJECT_ENVIRONMENT="$out/env"
uv sync --locked --project "$study/consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$out/install:$PWD"
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
if (( $# == 0 )); then set -- medium large super; fi
for tier in "$@"; do
    taskset -c "${CPU:-$cpu}" uv run --no-sync --locked --project "$study/consumer" \
        python -B -m benchmarks.lunar "$file" --tier "$tier" --out "$out/$tier"
done
.venv/bin/python -B "$study/report.py" --summarize-run "$out" | tee "$out/REPORT.md"
