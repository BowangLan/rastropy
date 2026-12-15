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
out=$(mktemp -d "$PWD/benchmark-results/gaussian-XXXXXXXX")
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
    "${runner[@]}" python -B "$study/check_consumer.py" sweep
    for arm in stock scope; do
        "${runner[@]}" --with pytest==9.2.0 --with gwcs==1.0.4 --with tqdm==4.70.1 \
            python -B "$study/check_consumer.py" "$arm"
    done
    exit 0
fi
guide="$out/aperture.rst"
catalog="$out/dr7qso.dat.gz"
curl -fsSL https://raw.githubusercontent.com/astropy/photutils/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst -o "$guide"
curl -fsSL https://das.sdss.org/va/qsocat/dr7qso.dat.gz -o "$catalog"
if [[ $mode == replay ]]; then
    "${runner[@]}" python -B "$study/replay.py" --guide "$guide" --catalog "$catalog"
    exit 0
fi
mkdir -p "$out/results"
measure_case() {
    local tier=$1 name=$2
    shift 2
    "${runner[@]}" python -B -m benchmarks.run --tier "$tier" --cases "$name" \
        --repeats 7 --warmups 1 --memory --seed 20261206 --timeout 3600 --allow-expensive \
        --events-dir "$out/events" --parity-artifacts-dir "$out/outputs" \
        --output "$out/results/$name-$tier.json" "$@"
}
measure_case medium photutils_aperture --photutils-guide "$guide"
for tier in medium large super; do
    measure_case "$tier" gaussian_grid
    measure_case "$tier" gaussian_catalog --sdss-dr7 "$catalog"
done
"${runner[@]}" python -B -m benchmarks.run --tier extreme --cases gaussian_grid gaussian_catalog \
    --output "$out/results/guards.json"
cp "$study/report.py" "$study/results.html" "$study/check_chart.mjs" "$out/"
"${runner[@]}" python -B "$out/report.py" --extract "$out"
echo "Results saved to $out"
