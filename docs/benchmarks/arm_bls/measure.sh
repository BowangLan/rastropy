#!/usr/bin/env bash
# Independent installations and one interpreter per timing.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
case "$(uname -s) $(uname -m)" in
  'Linux aarch64'|'Darwin arm64') ;;
  *) echo "Native ARM64 required" >&2; exit 2 ;;
esac
mkdir "${1:?Specify a new output folder}"
out=$(cd "$1" && pwd -P)
unset PYTHONPATH PYTHONOPTIMIZE VIRTUAL_ENV PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 SOURCE_DATE_EPOCH=1483228800 TZ=UTC
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl" CARGO_TARGET_DIR="$out/target"
mkdir "$out/records"
git diff --exit-code HEAD
uv --version
rustc --version --verbose
uv venv --python 3.12.16 "$out/build"
tools="$out/build/bin"
uv pip install --python "$tools/python" --only-binary :all: maturin==1.16.0
"$tools/python" -IB scripts/astropy8/stage.py "$out/astropy8"
PYO3_PYTHON="$tools/python" cargo test --lib --locked -- bls::unit:: bls::tests::contract timeseries_fp::tests
for version in 7 8; do
  project="$root"
  if [[ $version == 8 ]]; then project="$out/astropy8"; fi
  (
    cd "$project"
    "$tools/maturin" build --release --locked --interpreter "$tools/python" --out "$out/wheels$version"
  )
  wheels=("$out/wheels$version"/*.whl)
  [[ "${#wheels[@]}" == 1 && -f "${wheels[0]}" ]]
  uv venv --python 3.12.16 "$out/api$version"
  py="$out/api$version/bin/python"
  uv pip install --only-binary :all: --python "$py" "${wheels[0]}[timeseries]"
  uv pip check --python "$py"
  PYTHONPATH="$root" "$py" -BPs -m docs.benchmarks.arm_bls.check "$out/records/api$version.json"
done
cd "$out"
tag=timeseries8-20261221-7e4200f
curl -fsSL "https://github.com/BowangLan/rastropy/releases/download/$tag/timeseries.txt" -o timeseries.txt
cmp timeseries.txt "$root/docs/releases/$tag/timeseries.txt"
uv venv --python 3.12.16 preview
uv pip install --python preview/bin/python --only-binary :all: -r timeseries.txt
uv pip check --python preview/bin/python
export PYTHONPATH="$root"
preview/bin/python -BPs - <<'PY'
from pathlib import Path
from docs.benchmarks.astropy8_replay.public import expected, installation
print(installation(Path.cwd(), expected()))
PY
old=("$out"/rastropy-*.whl)
[[ "${#old[@]}" == 1 && -f "${old[0]}" ]]
git -C "$root" diff --exit-code HEAD
api8/bin/python -BPs -m docs.benchmarks.arm_bls.run run "$out/records" \
    "$out/preview/bin/python" "${old[0]}" "${wheels[0]}"
git -C "$root" diff --exit-code HEAD
