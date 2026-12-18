#!/usr/bin/env bash
# From a clean checkout, supply a tier and a new output directory.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development357
tier=$1
out=$(realpath -m "$2")
case "$tier" in
    medium) catalog=dr12/boss/qso/DR12Q/Superset_DR12Q.fits ;;
    large) catalog=dr16/eboss/qso/DR16Q/DR16Q_v4.fits ;;
    super) catalog=dr16/eboss/qso/DR16Q/DR16Q_Superset_v3.fits ;;
    *) exit 2 ;;
esac
mkdir "$out"
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD
fetch_catalog() {
    for host in dev-mirror.sdss.org data.sdss.org; do
        if curl --proto '=https' -fsSL --retry 2 --connect-timeout 15 --max-time 600 \
             --speed-limit 200000 --speed-time 60 --max-filesize 2482200000 \
             "https://$host/sas/$catalog" -o "$out/${catalog##*/}"; then
            return
        fi
    done
    return 1
}
fetch_catalog &
pid=$!
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
py="$out/tools/bin/python"
"$out/tools/bin/maturin" build --locked --release --interpreter "$py" --out "$out/wheels"
uv --no-cache pip install --python "$py" --target "$out/site" --link-mode copy \
    --no-deps "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for file in __init__ _fits_header_copy _fits_header_edits; do
    cmp "$root/src/rastropy/$file.py" "$out/site/rastropy/$file.py"
done
wait "$pid"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
