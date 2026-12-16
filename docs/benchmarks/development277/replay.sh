#!/usr/bin/env bash
# Run from a full Git checkout. Reuse a directory only for the same experiment.
set -euo pipefail
out=$(realpath -m "$1")
cpu=$2
shift 2
study=docs/benchmarks/development277
consumer=docs/benchmarks/development271/consumer
mkdir -p "$out/input" "$out/plots"
unset RASTROPY_DISABLE_ACCELERATION PYTHONPATH PYTHONOPTIMIZE
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/plots"
export SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
diagnose=0
if [[ "$*" == "--diagnose" ]]; then
  diagnose=1
  set -- original adapted
fi
if (( $# == 0 )); then set -- original adapted medium large super; fi

uv sync --locked --python 3.12.16 --extra benchmark-data
uv sync --locked --python 3.12.16 --project "$consumer"
for name in "$@"; do
  case "$name" in
    original|adapted)
      file="$out/input/astroplan-scheduling.rst"
      if [[ ! -f "$file" ]]; then
        curl --proto '=https' --fail --silent --show-error --location --retry 2 \
          https://raw.githubusercontent.com/astropy/astroplan/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst \
          -o "$file"
      fi
      echo "cb9573c9197011f12212f06d968993abc6c6a24c2e9ca9f366d533bae5384c2a  $file" | sha256sum -c -
      ;;
    medium|large|super)
      uv run --no-sync --locked python -B docs/benchmarks/development276/fetch.py "$out/input" --only fermi
      ;;
    *) echo "Unknown case $name" >&2; exit 1 ;;
  esac
done
if [[ ! -e "$out/ready" ]]; then
  mkdir "$out/wheels"
  uv run --no-sync --locked maturin build --locked --release \
    --interpreter "$PWD/.venv/bin/python" --out "$out/wheels"
  uv --no-cache pip install --link-mode copy --reinstall --no-deps \
    --target "$out/current" "$out/wheels/"*.whl
  cmp "$out/current/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
  cp -R "$out/current" "$out/previous"
  git show 98eebc09e7bf9f6fc2ab81c91d65fb8ee8922add:src/rastropy/time/_scales.py \
    > "$out/previous/rastropy/time/_scales.py"
  git rev-parse HEAD > "$out/ready"
fi
test "$(cat "$out/ready")" = "$(git rev-parse HEAD)"
uv run --no-sync --locked python -B - "$out" <<'PY'
import sys
from pathlib import Path
folder = Path(sys.argv[1])
for p in Path("src/rastropy").rglob("*.py"):
    if p.read_bytes() != (folder/"current"/p.relative_to("src")).read_bytes():
        raise ValueError(p)
PY
diff -r --exclude=__pycache__ --exclude=_scales.py \
  "$out/current/rastropy" "$out/previous/rastropy"
export PYTHONPATH="$PWD"
uv run --no-sync --locked --project "$consumer" python -B -c 'import matplotlib.pyplot'
if (( diagnose )); then
  mkdir -p "$out/workers"
  exec taskset -c "$cpu" uv run --offline --no-sync --locked --project "$consumer" \
    python -B "$study/diagnose.py" "$out/input" "$out/current" "$out/previous" \
    "$out/workers/diagnostics"
fi
for phase in gate timed; do
  opts=()
  if [[ "$phase" == gate ]]; then opts=(--gate); fi
  for name in "$@"; do
    if [[ "$name" == original && "$phase" == timed ]]; then continue; fi
    taskset -c "$cpu" uv run --offline --no-sync --locked --project "$consumer" \
      python -B "$study/run.py" "$out/input" "$name" --output "$out/workers" \
      --current "$out/current" --previous "$out/previous" "${opts[@]}"
  done
done
if (( $# == 5 )); then
  uv run --locked --no-sync python -B "$study/report.py" --fresh "$out/workers"
fi
