#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development377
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
"$py" -IS docs/benchmarks/development367/prefix.py "$out/inputs/Superset_DR12Q.fits" "$out/inputs/prefix.fits"
get_input() {
    local source="$1" url="$2" file="$out/inputs/$3"
    if [[ -n "$source" ]]; then
        ln -s "$(realpath -e "$source")" "$file"
    else
        curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 30 --max-time 900 "$url" -o "$file"
    fi
}
desi="redrock-sv3-dark-26065.fits"
sweep="sweep-180p045-190p050.fits"
get_input "${DESI_CATALOG:-}" \
    "https://data.desi.lbl.gov/public/edr/spectro/redux/fuji/healpix/sv3/dark/260/26065/$desi" "$desi"
get_input "${FERMI_EVENTS:-}" \
    "https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits" events.fits
get_input "${LEGACY_SWEEP:-}" \
    "https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.0/$sweep" "$sweep"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
taskset -c "$cpu" "$py" -Bs "$study/oracle.py" "$out/inputs" >"$out/reference.jsonl"
cmp "$study/reference.jsonl" "$out/reference.jsonl"
taskset -c "$cpu" "$py" -Bs "$study/observed.py" "$out/inputs" >"$out/observed.jsonl"
cmp "$study/observed.jsonl" "$out/observed.jsonl"
taskset -c "$cpu" "$py" -Bs "$study/negative.py" "$out/inputs"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for module in src/rastropy/{__init__,_config,_compat,_fits_*}.py; do
    cmp "$module" "$out/site/rastropy/$(basename "$module")"
done
PYTHONPATH="$out/site:$root" taskset -c "$cpu" "$py" -Bs "$study/field_check.py" "$out/inputs"
for tier in fibers exposures standard medium fermi legacy large super; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
git diff --exit-code HEAD
