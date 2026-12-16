#!/usr/bin/env bash
# Use a clean, full Git checkout and a new run folder. One wheel pair can serve all tiers.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development288
base=0285519b5946b81b3dd98f902dba5591952b77d8
out=$(realpath -m "$1")
shift
if [[ $# -eq 0 ]]; then set -- medium large super; fi
unset PYTHONPATH UV_PROJECT_ENVIRONMENT PYO3_PYTHON PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
git diff --exit-code HEAD -- rust src benchmarks examples "$study" Cargo.toml Cargo.lock build.rs uv.lock pyproject.toml
mkdir -p "$out"
uv sync --locked --python 3.12.16 --no-install-project
if [[ -z "${FERMI_FILE:-}" ]]; then
    .venv/bin/python -B docs/benchmarks/development276/fetch.py "$out" --only fermi
    FERMI_FILE="$out/fermi-w448.fits"
fi
mkdir "$out/old"
git archive "$base" Cargo.toml Cargo.lock build.rs rust src README.md pyproject.toml LICENSE | tar xf - -C "$out/old"
for file in Cargo.toml Cargo.lock build.rs pyproject.toml; do cmp "$file" "$out/old/$file"; done
for arm in previous current; do
    src=$root
    if [[ "$arm" == previous ]]; then src="$out/old"; fi
    (cd "$src" && "$root/.venv/bin/maturin" build --locked --release \
         --out "$out/wheel-$arm" --interpreter "$root/.venv/bin/python")
    uv --no-cache pip install --no-deps --link-mode copy --target "$out/$arm" "$out/wheel-$arm/"*.whl
    cmp "$out/$arm/rastropy/"*.so <(unzip -p "$out/wheel-$arm/"*.whl 'rastropy/*.so')
done
export PYTHONPATH="$root"
for tier in "$@"; do
    case "$tier" in
        medium|large|super) ;;
        *) echo "expected medium, large or super" >&2; exit 1 ;;
    esac
    taskset -c "$cpu" .venv/bin/python -B "$study/run.py" "$out" "$tier" "$FERMI_FILE"
done
