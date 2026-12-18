#!/usr/bin/env bash
set -euo pipefail
out=$(realpath -m "$1")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development318
radio=docs/benchmarks/development264/radio
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/site"
git diff --exit-code HEAD -- rust src build.rs Cargo.toml Cargo.lock pyproject.toml uv.lock "$study" "$radio"
fetch() {
    test -e "$out/$1" || curl --proto '=https' --retry 3 --max-time 300 -fsSL "$2" -o "$out/$1"
}
fetch hhli.fits "https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits"
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$radio" --python 3.12.16
py="$root/$radio/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
export MPLCONFIGDIR="$out/mpl" PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/grid.py" "$out"
