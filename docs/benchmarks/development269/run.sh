#!/usr/bin/env bash
# Run from a clean checkout on Linux x86-64.
set -euo pipefail
mode=${1:-replay}
case "$mode" in
    measure|replay|inputs) ;;
    *) echo "Expected measure, replay or inputs" >&2; exit 2 ;;
esac
study=$(cd "$(dirname "$0")" && pwd)
cd "$(git rev-parse --show-toplevel)"
if [[ -n $(git status --porcelain) ]]; then
    echo "Use a clean checkout for measurement attribution" >&2
    exit 1
fi
mkdir -p benchmark-results
out=$(mktemp -d "$PWD/benchmark-results/m17-XXXXXXXX")
echo "Run directory $out"
git rev-parse HEAD
unset PYTHONPATH UV_PROJECT_ENVIRONMENT PYO3_PYTHON
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
export SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv sync --locked --python 3.12
data=${M17_INPUTS:-"$out/inputs"}
uv run --locked --no-sync python -B -m benchmarks.m17 "$data" --download
if [[ $mode == inputs ]]; then exit 0; fi
uv run --locked --no-sync maturin build --release --locked --out "$out/wheels" \
    --interpreter "$PWD/.venv/bin/python"
uv pip install --no-deps --target "$out/install" "$out"/wheels/*.whl
export UV_PROJECT_ENVIRONMENT="$out/env"
uv sync --locked --project "$study/consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$out/install:$PWD"
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
if [[ -n ${CPU:-} ]]; then cpu="$CPU"; fi
runner=(taskset -c "$cpu" uv run --no-sync --locked --project "$study/consumer" python -B)
if [[ $mode == measure ]]; then
    "${runner[@]}" -m benchmarks.m17_series "$data" "$out/results"
else
    for tier in medium large super; do
        for arm in stock reuse; do
            "${runner[@]}" -m benchmarks.m17 "$data" --tier "$tier" --arm "$arm" \
                --output "$out/$tier-$arm.json"
        done
        "${runner[@]}" - "$out/$tier-stock.json" "$out/$tier-reuse.json" <<'PY'
import json, sys
from pathlib import Path
a,b = (json.loads(Path(p).read_bytes()) for p in sys.argv[1:])
if a["evidence"] != b["evidence"]:
    raise SystemExit(f"failed parity on {a['tier']}")
print(a["tier"], "matched", b["route"])
PY
    done
fi
