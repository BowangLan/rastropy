#!/usr/bin/env bash
set -euo pipefail
out=$(realpath -m "$1")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development353
notebook=docs/benchmarks/development215/notebook
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir "$out"
git diff --exit-code 5e61f8fb09155950fcdf5bc2248b49d26f1200ea HEAD -- rust src Cargo.toml Cargo.lock build.rs pyproject.toml uv.lock \
    ':(exclude)rust/src/lib.rs' ':(exclude)rust/src/plot.rs' \
    ':(exclude)src/rastropy/__init__.py' ':(exclude)src/rastropy/_plot_legends.py'
test ! -e "$out/current"
git diff --exit-code HEAD -- rust src Cargo.toml Cargo.lock build.rs pyproject.toml uv.lock "$study" "$notebook"
uv sync --locked --python 3.12.16 --no-install-project
py="$root/.venv/bin/python"
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
"$py" -B docs/benchmarks/development272/kepler_inputs.py
.venv/bin/maturin build --locked --release --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/current" "$out/wheels/"*.whl
cmp "$out/current/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cp -R "$out/current" "$out/previous"
uv sync --locked --project "$notebook" --python "$py"
py="$root/$notebook/.venv/bin/python"
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/driver.py" "$out"
