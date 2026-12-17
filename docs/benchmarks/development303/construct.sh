#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development303
task=$1
out=$(realpath -m "$2")
unset PYTHONOPTIMIZE PYTHONPATH RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT PYO3_PYTHON
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD -- src rust build.rs Cargo.toml Cargo.lock uv.lock pyproject.toml "$study" examples/kepler_time_lookup.py
mkdir -p "$out"
test ! -e "$out/site"
case "$task" in
    sampled|binned) python3 -IS docs/benchmarks/development272/kepler_inputs.py ;;
    million|shuffled) ;;
    *) exit 2 ;;
esac
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
py="$out/tools/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat __init__ table/__init__ table/_lookup table/_time_lookup time/__init__ time/_order; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$out/site:$root"
exec taskset -c "$cpu" "$py" -Bs "$study/construction.py" "$out" "$task"
