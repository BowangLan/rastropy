#!/usr/bin/env bash
# Exercise the commands in the README with a new environment for every interpreter.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
case "$1" in
  7) tag=preview-20261221-730d964 ;;
  8) tag=timeseries8-20261221-730d964 ;;
  *) echo 'Use edition 7 or 8' >&2; exit 2 ;;
esac
edition=$1
mkdir "${2:?supply a new output directory}"
out=$(cd "$2" && pwd -P)
unset VIRTUAL_ENV PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONNOUSERSITE=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl" UV_CACHE_DIR="$out/cache"
cd "$out"
mkdir records
base="https://github.com/BowangLan/rastropy/releases/download/$tag"
for file in SHA256SUMS builds.json timeseries.txt; do
  curl --fail --silent --show-error --location "$base/$file" -o "$file"
  cmp "$file" "$root/docs/releases/$tag/$file"
done
for abi in 3.12 3.11 3.13; do
  mkdir "$out/$abi"
  cd "$out/$abi"
  uv venv --python "$abi"
  uv pip install --only-binary :all: -r "$base/timeseries.txt"
  uv pip check
  .venv/bin/rastropy doctor --probe
  PYTHONPATH="$root" .venv/bin/python -BPs -m docs.benchmarks.demo_local.download \
    "$edition" "$PWD" "$out/records/$abi.json"
done
