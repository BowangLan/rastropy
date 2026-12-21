#!/usr/bin/env bash
# Run in a checkout with uv. Use a new directory outside the checkout.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
mkdir "${1:?Specify a new directory}"
out=$(cd "$1" && pwd -P)
unset PYTHONPATH PYO3_PYTHON VIRTUAL_ENV UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
export VECLIB_MAXIMUM_THREADS=1 BLIS_NUM_THREADS=1
tag=timeseries8-20261221-7e4200f
base="https://github.com/BowangLan/rastropy/releases/download/$tag"
cd "$out"
for item in timeseries.txt builds.json SHA256SUMS; do
  curl -fsSL "$base/$item" -o "$item"
  cmp "$item" "$root/docs/releases/$tag/$item"
done
script="$root/examples/ztf_blocks.py"
input="$root/docs/benchmarks/keller_sample/epochs.csv"
for version in 3.11 3.12 3.13; do
  (
    mkdir "$version"
    cd "$version"
    py="$version"
    if [[ "$version" = "3.12" ]]; then py=3.12.16; fi
    uv venv --python "$py"
    uv pip install --only-binary :all: -r ../timeseries.txt
    uv pip check
    .venv/bin/rastropy doctor
    .venv/bin/python -IB "$script" "$input" original.csv
    .venv/bin/rastropy profile --scope bayesian-blocks --json profile.json "$script" "$input" fast.csv
    cmp original.csv fast.csv
    .venv/bin/python -IB "$root/scripts/check_timeseries_wheel.py"
    PYTHONPATH="$root" .venv/bin/python -BPs -m docs.benchmarks.astropy8_replay.public .
  )
done
git -C "$root" diff --exit-code HEAD
[[ "${2:-}" != "--install-only" ]] || exit 0
wheel=("$out"/3.12/rastropy-*.whl)
[[ "${#wheel[@]}" == 1 && -f "${wheel[0]}" ]]
export PYTHONPATH="$root"
for job in infrared j1637; do
  3.12/.venv/bin/python -BPs -m docs.benchmarks.astropy8_cost.run "$job" "$out/$job" "${wheel[0]}"
done
git -C "$root" diff --exit-code HEAD
