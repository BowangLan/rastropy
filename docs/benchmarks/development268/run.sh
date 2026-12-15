#!/usr/bin/env bash
# Run from the top level of a clean source checkout.
set -euo pipefail
mode=${1:-}
case "$mode" in
    measure|replay|stock|tests) ;;
    *) echo "Expected measure, replay, stock or tests" >&2; exit 2 ;;
esac
study=$(cd "$(dirname "$0")" && pwd)
cd "$(git rev-parse --show-toplevel)"
if [[ -n $(git status --porcelain) ]]; then
    echo "Use a clean checkout for source attribution" >&2
    exit 1
fi
mkdir -p benchmark-results
out=$(mktemp -d "$PWD/benchmark-results/spectra-XXXXXXXX")
echo "Working in $out"
git rev-parse HEAD
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
unset PYTHONPATH UV_PROJECT_ENVIRONMENT PYO3_PYTHON
uv sync --locked --python 3.12
uv run --locked --no-sync maturin build --release --locked --out "$out/wheels" \
    --interpreter "$PWD/.venv/bin/python"
uv pip install --no-deps --target "$out/install" "$out"/wheels/*.whl
export UV_PROJECT_ENVIRONMENT="$out/env"
uv sync --locked --project "$study/consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$out/install:$PWD"
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
if [[ -n ${CPU:-} ]]; then cpu="$CPU"; fi
runner=(taskset -c "$cpu" uv run --no-sync --locked --project "$study/consumer")
if [[ $mode == tests ]]; then
    for backend in stock scoped; do
        "${runner[@]}" --with pytest==9.2.0 python -B "$study/upstream.py" "$backend"
    done
    exit 0
fi

guide=${SPECUTILS_GUIDE:-$out/index.rst}
spectrum=${SDSS_SPECTRUM:-$out/spec.fits}
atlas=${SOLAR_ATLAS:-$out/solar}
if [[ -z ${SPECUTILS_GUIDE:-} ]]; then
    curl -fsSL 'https://raw.githubusercontent.com/astropy/specutils/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst' -o "$guide"
fi
if [[ -z ${SDSS_SPECTRUM:-} ]]; then
    curl -fsSL 'https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits' -o "$spectrum"
fi
if [[ -z ${SOLAR_ATLAS:-} ]]; then
    curl -fsSL 'https://www.astro.physik.uni-goettingen.de/research/flux_atlas/solar_atlas_V1_405-1065' -o "$atlas"
fi
if [[ $mode != measure ]]; then
    args=(--guide "$guide" --spectrum "$spectrum" --atlas "$atlas")
    if [[ $mode == stock ]]; then args+=(--stock); fi
    "${runner[@]}" python -B "$study/replay.py" "${args[@]}"
    exit 0
fi

mkdir -p "$out/results"
measure_spectrum() {
    local name=$1 tier=$2 rounds=$3 warmups=$4
    shift 4
    "${runner[@]}" python -B -m benchmarks.run --tier "$tier" --cases "$name" \
        --repeats "$rounds" --warmups "$warmups" --memory --seed 20261215 --timeout 3600 \
        --allow-expensive --max-memory-mib 3328 --events-dir "$out/events" \
        --parity-artifacts-dir "$out/outputs" \
        --output "$out/results/$name-$tier.json" "$@"
}
measure_spectrum specutils_quickstart medium 21 2 --specutils-guide "$guide" --sdss-spectrum "$spectrum"
for tier in medium large super; do
    measure_spectrum solar_jacobian "$tier" 7 1 --solar-atlas "$atlas"
    measure_spectrum solar_continuum "$tier" 7 1 --solar-atlas "$atlas"
done
"${runner[@]}" python -B -m benchmarks.run --tier extreme --cases solar_jacobian solar_continuum \
    --solar-atlas "$atlas" --output "$out/results/guards.json"
cp "$study/report.py" "$study/results.html" "$study/check_chart.mjs" "$out/"
"${runner[@]}" python -B "$out/report.py" --extract "$out"
echo "Measurements saved to $out"
