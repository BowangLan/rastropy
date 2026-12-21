#!/usr/bin/env bash
# Probe a native runner. No uploads to a package registry or release.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
case "$(uname -sm)" in "Linux aarch64"|"Darwin arm64") ;; *) echo "Need a native ARM64 machine" >&2;exit 2;; esac
out=${1:?new absolute output folder}
[[ "$out" = /* ]]
mkdir "$out"
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export SOURCE_DATE_EPOCH=1483228800 PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl" CARGO_TARGET_DIR="$out/target"
uname -sm
uv --version
rustc --version --verbose
git rev-parse HEAD
git diff --exit-code HEAD
uv venv --python 3.12.16 "$out/tools"
uv pip install --only-binary :all: --python "$out/tools/bin/python" maturin==1.16.0
"$out/tools/bin/maturin" build --release --locked --interpreter "$out/tools/bin/python" --out "$out/wheels"
wheel=("$out"/wheels/*.whl)
[[ ${#wheel[@]} == 1 && -f "${wheel[0]}" ]]
uv venv --python 3.12.16 "$out/test"
bin="$out/test/bin"
uv pip install --only-binary :all: --python "$bin/python" "${wheel[0]}[timeseries]"
uv pip check --python "$bin/python"
cd "$out"
"$bin/python" -IB "$root/docs/benchmarks/arm_timeseries/probe.py" probe.json
git -C "$root" diff --exit-code HEAD
