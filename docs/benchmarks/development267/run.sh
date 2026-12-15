#!/usr/bin/env bash
# Run from a clean Rastropy source checkout. All output goes to an ignored directory.
set -euo pipefail
mode=${1:-}
case "$mode" in
    measure|replay|tests) ;;
    *) echo 'Expected measure, replay or tests' >&2; exit 2 ;;
esac
study=$(cd "$(dirname "$0")" && pwd)
cd "$(git rev-parse --show-toplevel)"
if [[ -n $(git status --porcelain) ]]; then
    echo "Use a clean checkout for source attribution" >&2
    exit 1
fi
mkdir -p benchmark-results
out=$(mktemp -d "$PWD/benchmark-results/ccd-reduction-XXXXXXXX")
echo "Working in $out"
git rev-parse HEAD
export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
unset PYTHONPATH UV_PROJECT_ENVIRONMENT
uv sync --locked --python 3.12
uv run --locked --no-sync maturin build --release --locked --out "$out/wheels" \
    --interpreter "$PWD/.venv/bin/python"
uv pip install --no-deps --target "$out/install" "$out"/wheels/*.whl
export UV_PROJECT_ENVIRONMENT="$out/env"
uv sync --locked --project "$study/consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$out/install:$PWD"
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
if [[ -n "${CPU:-}" ]]; then cpu="$CPU"; fi
runner=(taskset -c "$cpu" uv run --no-sync --locked --project "$study/consumer")
if [[ $mode == tests ]]; then
    for arm in stock scoped; do
        "${runner[@]}" --with pytest==9.2.0 python -B "$study/upstream.py" "$arm"
    done
    exit 0
fi

guide="$out/reduction_toolbox.rst"
frame="$out/ccd.043.0.fits"
curl -fsSL https://raw.githubusercontent.com/astropy/ccdproc/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst -o "$guide"
if [[ -n "${LFC_FRAME:-}" ]]; then
    frame="$LFC_FRAME"
else
    curl -fsSL https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content \
        -o "$out/lfc.tar.bz2"
    "${runner[@]}" python -B "$study/frame.py" "$out/lfc.tar.bz2" "$frame"
fi
if [[ $mode == replay ]]; then
    "${runner[@]}" python -B "$study/replay.py" --guide "$guide" --frame "$frame"
    exit 0
fi

measure_case() {
    local directory=$1 tier=$2 name=$3 rounds=$4 warmups=$5 seed=$6
    shift 6
    mkdir -p "$directory/results"
    "${runner[@]}" python -B -m benchmarks.run --tier "$tier" --cases "$name" \
        --repeats "$rounds" --warmups "$warmups" --memory --seed "$seed" --timeout 3600 \
        --allow-expensive --events-dir "$directory/events" \
        --parity-artifacts-dir "$directory/outputs" \
        --output "$directory/results/$name-$tier.json" "$@"
}
measure_case "$out" medium ccdproc_reduction 7 1 20261206 --ccdproc-guide "$guide"
for tier in medium large super; do
    measure_case "$out" "$tier" lfc_cosmicray 7 1 20261206 --image-fits "$frame"
done
"${runner[@]}" python -B -m benchmarks.run --tier extreme --cases lfc_cosmicray \
    --image-fits "$frame" --output "$out/results/guards.json"
measure_case "$out/confirmation" medium ccdproc_reduction 31 2 20261215 --ccdproc-guide "$guide"
cp "$study/report.py" "$study/results.html" "$study/check_chart.mjs" "$out/"
"${runner[@]}" python -B "$out/report.py" --extract "$out"
echo "Results saved to $out"
