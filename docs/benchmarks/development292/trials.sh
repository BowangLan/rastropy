#!/usr/bin/env bash
# One fresh, disposable output directory per independent trial audit.
set -euo pipefail
out=$(realpath -m "$1")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development292
consumer=$study/consumer
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/raw"
git diff --exit-code HEAD -- rust src "$study" "$consumer" Cargo.toml Cargo.lock pyproject.toml uv.lock build.rs
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
export MPLCONFIGDIR="$out/mpl" GAMMAPY_DATA="${CRAB_INPUTS:-$out/inputs}"
export PYTHONPATH="$out/site:$root"
exec taskset -c "$cpu" "$consumer/.venv/bin/python" -sB "$study/qualify.py" "$out"
