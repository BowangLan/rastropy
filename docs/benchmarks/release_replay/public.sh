#!/usr/bin/env bash
# Inside the checkout, install public downloads in three new environments.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
mkdir "${1:?Specify a new directory}"
out=$(cd "$1" && pwd -P)
unset PYTHONPATH PYO3_PYTHON VIRTUAL_ENV UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
tag=preview-20261221-b6811fd
req="https://github.com/BowangLan/rastropy/releases/download/$tag/timeseries.txt"
input="$root/docs/benchmarks/keller_sample/epochs.csv"
script="$root/examples/ztf_blocks.py"
mod=docs.benchmarks.release_replay.public
cd "$out"
curl -fsSL "$req" -o timeseries.txt
cmp timeseries.txt "$root/docs/releases/$tag/timeseries.txt"
for version in 3.11 3.12 3.13; do
  (
    mkdir "$version"
    cd "$version"
    uv venv --python "$version"
    uv pip install --only-binary :all: -r ../timeseries.txt
    uv pip check
    .venv/bin/rastropy doctor
    .venv/bin/python -IB "$script" "$input" original.csv
    .venv/bin/rastropy profile --scope bayesian-blocks --json profile.json "$script" "$input" fast.csv
    cmp original.csv fast.csv
    .venv/bin/python -IB "$root/scripts/check_timeseries_wheel.py"
    PYTHONPATH="$root" .venv/bin/python -PBs -m "$mod" inspect inspected.json
  )
done
export PYTHONPATH="$root"
for task in original scoped combine; do
  echo "J1637+4917 $task"
  3.12/.venv/bin/python -PBs -m "$mod" "$task" "$task.json"
done
git -C "$root" diff --exit-code HEAD
