#!/usr/bin/env bash
# From a clean full clone. Optional arguments select one or more cases.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
[[ -z "$(git status --porcelain)" ]] || { echo "Use a clean checkout"; exit 1; }
unset PYTHONPATH UV_PROJECT_ENVIRONMENT PYO3_PYTHON
study="$root/docs/benchmarks/development271"
mkdir -p benchmark-results
out=$(mktemp -d "$root/benchmark-results/grids-XXXXXXXX")
echo "Run directory $out"
data=${GRID_DATA:-"$out/inputs"}
mkdir -p "$data" "$out/source"
fetch_grid_input() {
    if [[ ! -f "$data/$1" ]]; then curl -fLsS "$2" -o "$data/$1"; fi
    echo "$3  $data/$1" | sha256sum -c -
}
if (( $# == 0 )); then set -- original adapted medium large super; fi
for name in "$@"; do
    case "$name" in
        original|adapted)
            fetch_grid_input astroplan-scheduling.rst \
            https://raw.githubusercontent.com/astropy/astroplan/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst \
            cb9573c9197011f12212f06d968993abc6c6a24c2e9ca9f366d533bae5384c2a ;;
        medium|large|super)
            fetch_grid_input sdss-dr7qso.dat.gz https://das.sdss.org/va/qsocat/dr7qso.dat.gz \
            7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db ;;
        *) echo "Unknown case $name";exit 1 ;;
    esac
done
uv sync --locked --python 3.12
git archive 6a82851f0bce49d49ed534c32e45cfafd01288b6 | tar -xf - -C "$out/source"
for version in previous current; do
    source_dir=$root
    if [[ "$version" == previous ]]; then source_dir="$out/source"; fi
    (cd "$source_dir" && "$root/.venv/bin/maturin" build --locked --release \
        --interpreter "$root/.venv/bin/python" --out "$out/wheels-$version")
    uv pip install --no-deps --target "$out/$version" "$out/wheels-$version"/*.whl
done
export UV_PROJECT_ENVIRONMENT="$out/env"
uv sync --locked --project "$study/consumer" --python "$root/.venv/bin/python"
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
for name in "$@"; do
    taskset -c "${CPU:-$cpu}" uv run --no-sync --locked --project "$study/consumer" python -B \
        -m benchmarks.schedule_grids "$data" --case "$name" --output "$out" \
        --previous "$out/previous" --current "$out/current"
done
PYTHONPATH="$root" .venv/bin/python -B "$study/report.py" --fresh "$out" | tee "$out/REPORT.md"
