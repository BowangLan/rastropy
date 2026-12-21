#!/usr/bin/env bash
# Compare the public files with the manifests in this checkout, then run in a clean venv.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
case "$1" in
  7) tag=preview-20261221-c4cadf2 ;;
  8) tag=timeseries8-20261221-c4cadf2 ;;
  *) echo 'Use edition 7 or 8' >&2; exit 2 ;;
esac
edition=$1
mkdir "${2:?supply a new output directory}"
out=$(cd "$2" && pwd -P)
unset VIRTUAL_ENV PYO3_PYTHON PYTHONPATH PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT
unset RASTROPY_DISABLE_ACCELERATION
export PYTHONNOUSERSITE=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
cd "$out"
mkdir records
base="https://github.com/BowangLan/rastropy/releases/download/$tag"
for f in SHA256SUMS builds.json timeseries.txt; do
    curl --fail --silent --show-error --location "$base/$f" -o "$f"
    cmp "$f" "$root/docs/releases/$tag/$f"
done
for abi in 3.11 3.13 3.12; do
    mkdir "$out/$abi"
    cd "$out/$abi"
    uv venv --python "$abi"
    uv pip install --only-binary :all: -r "$out/timeseries.txt"
    uv pip check
    py="$PWD/.venv/bin/python"
    cli="$PWD/.venv/bin/rastropy"
    "$cli" doctor --probe
    data="$root/docs/benchmarks/keller_sample/epochs.csv"
    script="$root/examples/ztf_blocks.py"
    "$py" -IB "$script" "$data" original.csv
    "$cli" profile --scope bayesian-blocks --json profile.json "$script" "$data" fast.csv
    cmp original.csv fast.csv
    if [[ "$abi" == 3.12 ]]; then
        for arm in stock rust; do
            PYTHONPATH="$root" "$py" -BPs -m docs.benchmarks.doctor_check.eclipses "$arm" "$arm.json"
        done
    fi
    PYTHONPATH="$root" "$py" -BPs -m docs.benchmarks.doctor_check.public \
        "$edition" "$PWD" "$out/records/$abi.json"
done
