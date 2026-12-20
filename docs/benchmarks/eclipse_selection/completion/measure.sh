#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
[[ "$2" =~ ^([0-9]|[1-5][0-9]|6[0-3])$ && "$3" =~ ^[0-5]$ ]] || exit 2
study=docs/benchmarks/eclipse_selection
revision=057cbbbfa929a635291c3f5e36ee74b3af823906
out=$(realpath -m "$1")
mkdir "$out" "$out/original"
git diff --exit-code HEAD
git rev-parse HEAD
# Build the original package, independent of later development.
git archive "$revision" -- Cargo.toml Cargo.lock build.rs LICENSE README.md pyproject.toml uv.lock src/rastropy rust/src | tar -x -C "$out/original"
git ls-tree -r --name-only "$revision" rust/src src/rastropy | grep -E '\.(py|rs)$' | LC_ALL=C sort | cmp - "$study/sources.txt"
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
py="$out/tools/bin/python"
(
  cd "$out/original"
  UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
  "$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
)
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
taskset -c "$cpu" "$py" -BPs "$study/completion/run.py" "$out" "$2" "$3"
git diff --exit-code HEAD
