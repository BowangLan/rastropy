#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/sparse_dispatch
out=$(realpath -m "$1")
mkdir "$out"
case "${2:-}" in medium|large|super|smoke) ;; *) echo "unknown tier" >&2; exit 2;; esac
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
export PYTHONPATH="$root"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
old=$("$py" -BPs -c 'from docs.benchmarks.sparse_dispatch.study import BASELINE; print(BASELINE)')
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
git diff --name-only "$old" HEAD -- Cargo.toml Cargo.lock build.rs pyproject.toml uv.lock src/rastropy rust |
  cmp - <(printf '%s\n' src/rastropy/stats/_events.py)
dest="$out/current"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$dest/wheels"
uv pip install --no-deps --python "$py" --target "$dest/site" --link-mode copy "$dest"/wheels/*.whl
cmp "$dest/site/rastropy/"*.so <(unzip -p "$dest/wheels/"*.whl 'rastropy/*.so')
mkdir "$out/prior"
cp -R "$dest/site" "$out/prior/site"
git show "$old:src/rastropy/stats/_events.py" > "$out/prior/site/rastropy/stats/_events.py"
taskset -c "$cpu" "$py" -BPs "$study/run.py" "$out" "$2"
git diff --exit-code HEAD
