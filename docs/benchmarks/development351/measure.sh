#!/usr/bin/env bash
# One fresh, disposable output directory per matched Crab round.
set -euo pipefail
slot=$1
out=$(realpath -m "$2")
case "$slot" in [0-7]) ;; *) echo "Expected zero-based round 0 to 7" >&2; exit 1 ;; esac
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development351
consumer=docs/benchmarks/development292/consumer
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/raw"
git diff --exit-code HEAD -- rust src "$study" "$consumer" Cargo.toml Cargo.lock pyproject.toml uv.lock build.rs
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cmp "$out/site/rastropy/_gammapy_regions.py" "$root/src/rastropy/_gammapy_regions.py"
cmp "$out/site/rastropy/_gammapy_maps.py" "$root/src/rastropy/_gammapy_maps.py"
cmp "$out/site/rastropy/_wcs_components.py" "$root/src/rastropy/_wcs_components.py"
cmp "$out/site/rastropy/_frame_copy.py" "$root/src/rastropy/_frame_copy.py"
cmp "$out/site/rastropy/_gammapy_batch.py" "$root/src/rastropy/_gammapy_batch.py"
export MPLCONFIGDIR="$out/mpl" GAMMAPY_DATA="${CRAB_INPUTS:-$out/inputs}"
exec taskset -c "$cpu" "$consumer/.venv/bin/python" -sB "$study/run.py" "$out" "$slot"
