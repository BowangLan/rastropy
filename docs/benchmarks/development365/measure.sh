#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development365
project=docs/benchmarks/development215/notebook
out=$(realpath -m "$1")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project --extra parquet
UV_PROJECT_ENVIRONMENT="$out/lk" uv sync --locked --python 3.12.16 --project "$project" --no-install-project
tools="$out/tools/bin/python"
py="$out/lk/bin/python"
export PYTHONPATH="$root"
tiers=(standard medium large super)
"$tools" -Bs "$study/stage.py" "${GAIA_HATS_CACHE:-$out/ranges}" "$out/inputs" "${tiers[@]}"
"$py" -Bs "$study/reference.py" "$out/inputs" "${tiers[@]}" > "$out/reference.jsonl"
cmp "$study/reference.jsonl" "$out/reference.jsonl"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat _coordinate_text _quantity_scope _unit_system _geometry __init__ coordinates/__init__ coordinates/_space_motion; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
sha256sum "$out/wheels/"*.whl "$out/site/rastropy/"*.so
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
for tier in "${tiers[@]}"; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
