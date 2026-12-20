#!/usr/bin/env bash
# Measure launch through interpreter shutdown on one Linux CPU.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$2")
mkdir "$out"
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD
input="$out/Superset_DR12Q.fits"
case "$1" in
    maps)
        args=(--scope fits-header-copies --scope fits-header-edits
            examples/sdss_redshift_maps.py "$input" maps)
        ;;
    medium|large|super)
        args=(--scope jackknife examples/sdss_jackknife.py "$input" sample.ecsv --tier "$1")
        ;;
    *) exit 2 ;;
esac
python3 -IS docs/benchmarks/development357/download.py dr12/boss/qso/DR12Q/Superset_DR12Q.fits \
    115951680 "$out"
echo "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84  $input" | sha256sum -c -
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --compile-bytecode --python 3.12.16
py="$out/tools/bin/python"
"$out/tools/bin/maturin" build --locked --release --interpreter "$py" --out "$out/wheels"
uv --no-cache pip install --compile-bytecode --no-deps --python "$py" "$out/wheels/"*.whl
site=$("$py" -Ic 'import pathlib,rastropy;print(pathlib.Path(rastropy.__file__).parent)')
cmp "$site/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for name in __init__ __main__ benchmark _benchmark_report _fits_header_copy _fits_header_edits; do
    cmp "src/rastropy/$name.py" "$site/$name.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$py" -m rastropy.benchmark --out "$out/results" --rounds 24 "${args[@]}"
"$py" -m rastropy.benchmark --check "$out/results"
git diff --exit-code HEAD
