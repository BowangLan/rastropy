#!/usr/bin/env bash
# Run from a full clone. ZTF_FILE can point to a previously saved tile.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
unset PYTHONPATH UV_PROJECT_ENVIRONMENT PYO3_PYTHON SOURCE_DATE_EPOCH
study=docs/benchmarks/development272
notebook=docs/benchmarks/development215/notebook
mkdir -p benchmark-results
out=$(mktemp -d "$root/benchmark-results/transits-XXXXXXXX")
echo "Run directory $out"
uv sync --python 3.12 --locked --extra benchmark-data
cpu=$(.venv/bin/python -c 'import os;print(min(os.sched_getaffinity(0)))')
cpu=${CPU:-$cpu}
mkdir "$out/source"
git archive 34ec8b1eace23553885a3880d6a54222f24544a6 | tar -xf - -C "$out/source"
for version in previous current; do
    src="$root"
    if [[ "$version" == previous ]]; then src="$out/source"; fi
    (cd "$src" && "$root/.venv/bin/maturin" build --locked --release \
         --interpreter "$root/.venv/bin/python" --out "$out/wheel-$version")
    uv pip install --no-deps --target "$out/$version" "$out/wheel-$version"/*.whl
done

if (( $# == 0 )); then set -- notebook medium large super; fi
tiers=()
for part in "$@"; do
    case "$part" in
        notebook)
            .venv/bin/python "$study/kepler_inputs.py"
            uv sync --locked --project "$notebook" --python "$root/.venv/bin/python"
            taskset -c "$cpu" uv run --no-sync --locked --project "$notebook" python -B \
                "$notebook/measure.py" --wheel "$out"/wheel-current/*.whl \
                --output "$out/notebook" --rounds 5 --warmups 1 --seed 20261218 ;;
        medium|large|super) tiers+=("$part") ;;
        *) echo "Unknown selection $part" >&2; exit 1 ;;
    esac
done
if (( ${#tiers[@]} )); then
    catalog=${ZTF_FILE:-"$out/ztf.parquet"}
    if [[ ! -f "$catalog" ]]; then
        url=$(.venv/bin/python -c 'from benchmarks.ztf import PINNED_REFERENCE;print(PINNED_REFERENCE["url"])')
        curl -fLsS "$url" -o "$catalog"
    fi
    taskset -c "$cpu" uv run --no-sync --locked python -B -m benchmarks.transit_survey run \
        --catalog "$catalog" --output "$out/survey" --previous "$out/previous" \
        --current "$out/current" --tiers "${tiers[@]}"
    taskset -c "$cpu" .venv/bin/python -B "$study/memory.py" measure \
        "$out/survey" "$out/previous" "$out/current"
    if [[ -f "$out/survey/super.jsonl" ]]; then
        OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
            RAYON_NUM_THREADS=1 PYTHONHASHSEED=0 PYTHONPATH="$out/current:$root" \
            taskset -c "$cpu" .venv/bin/python -B "$study/individual.py" "$out/survey"
    fi
fi
PYTHONPATH="$root" .venv/bin/python -B "$study/report.py" --fresh "$out" | tee "$out/REPORT.md"
