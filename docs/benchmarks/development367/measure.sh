#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development367
fetch=docs/benchmarks/development357/download.py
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

if [[ -n "${SDSS_CATALOGS:-}" ]]; then
    mkdir "$out/inputs"
    for name in Superset_DR12Q DR16Q_v4 DR16Q_Superset_v3; do
        ln -s "$(realpath -e "$SDSS_CATALOGS/$name.fits")" "$out/inputs/$name.fits"
    done
else
    mkdir "$out/inputs"
    "$py" -IS "$fetch" dr12/boss/qso/DR12Q/Superset_DR12Q.fits 115951680 "$out/inputs"
    "$py" -IS "$fetch" dr16/eboss/qso/DR16Q/DR16Q_v4.fits 1718484480 "$out/inputs"
    "$py" -IS "$fetch" dr16/eboss/qso/DR16Q/DR16Q_Superset_v3.fits 2482200000 "$out/inputs"
fi
"$py" -IS "$study/prefix.py" "$out/inputs/Superset_DR12Q.fits" "$out/inputs/prefix.fits"
export PYTHONPATH="$root"
"$py" -Bs "$study/reference.py" "$out/inputs" >"$out/reference.jsonl"
cmp "$study/reference.jsonl" "$out/reference.jsonl"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for module in __init__ _config _compat _fits_detach _fits_text table/__init__ table/_records; do
    cmp "src/rastropy/$module.py" "$out/site/rastropy/$module.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
for tier in standard medium large super; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
