#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/eclipse_budget
case "$2" in 0|1|2|3|4|5|6|7|smoke) ;; *) echo "unknown batch" >&2; exit 2;; esac
out=$(realpath -m "$1")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
sources=docs/benchmarks/bls_screen/sources.txt
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$sources"
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl" CARGO_TARGET_DIR="$out/target"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
while read -r path; do
  if [[ "$path" == src/*.py ]]; then
    cmp "$path" "$out/site/${path#src/}"
  fi
done < "$sources"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
taskset -c "$cpu" "$py" -BPs "$study/run.py" "$out" "$2"
git diff --exit-code HEAD
