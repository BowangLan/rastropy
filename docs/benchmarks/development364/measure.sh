#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development364
prior=docs/benchmarks/development363
out=$(realpath -m "$1")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
export PYTHONPATH="$root"
local_data=()
if [[ -n "${EARTHLOCATION_DATA:-}" ]]; then local_data+=("$(realpath "$EARTHLOCATION_DATA")"); fi
"$py" -Bs "$study/stage.py" "$out/inputs" "${local_data[@]}"
tiers=(standard medium large super)
"$py" -Bs "$prior/reference.py" "$out/inputs" "${tiers[@]}" > "$out/ft2.jsonl"
tail -n +2 "$prior/reference.jsonl" | cmp - "$out/ft2.jsonl"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat _coordinate_text _quantity_scope _unit_system _fits_detach __init__ coordinates/__init__ coordinates/_geodetic; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
sha256sum "$out/wheels/"*.whl "$out/site/rastropy/"*.so
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
for tier in "${tiers[@]}"; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
