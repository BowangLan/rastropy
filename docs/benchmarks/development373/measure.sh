#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development373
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
if [[ -n "${FITS_IMAGES:-}" ]]; then
    ln -s "$(realpath -e "$FITS_IMAGES")" "$out/inputs"
else
    "$py" -Bs "$study/inputs.py" "$out/inputs"
fi
"$py" -Bs "$study/oracle.py" "$out/inputs" >"$out/reference.json"
cmp "$study/reference.json" "$out/reference.json"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for module in src/rastropy/{__init__,_config,_compat,_fits_*}.py; do
    cmp "$module" "$out/site/rastropy/$(basename "$module")"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
PYTHONPATH="$out/site:$root" taskset -c "$cpu" "$py" -Bs "$study/field_check.py" "$out/inputs"
for tier in horse hst hst_first chips jwst jwst_first jwst_headers tess tess_first tess_headers tess_copy flags crop m13 stack; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
"$py" -Bs "$study/oracle.py" "$out/inputs" >"$out/after.json"
cmp "$study/reference.json" "$out/after.json"
git diff --exit-code HEAD
