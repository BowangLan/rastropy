#!/usr/bin/env bash
# Run from the checkout. A failed check leaves no published artifact.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
py=${1:?Specify Python 3.11, 3.12 or 3.13}
case "$py" in 3.11|3.12|3.13) ;; *) echo "Unsupported Python" >&2; exit 2;; esac
[[ "$(uname -s)" = Linux && "$(uname -m)" = x86_64 ]]
out=$(realpath -m "${2:?Specify a new output directory}")
mkdir "$out"
out=$(realpath "$out")
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export SOURCE_DATE_EPOCH=1483228800 PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
uv --version
rustc --version
gcc --version
git rev-parse HEAD
uv lock --check
uv venv --python "$py" "$out/tools"
bindir="$out/tools/bin"
uv pip install --only-binary :all: --python "$bindir/python" maturin==1.16.0 ziglang==0.14.1
"$bindir/python" -IB scripts/build_sdist.py --out-dir "$out/sdist"
mkdir "$out/source"
tar -xzf "$out"/sdist/*.tar.gz -C "$out/source"
(
  cd "$out"/source/rastropy-*
  export PATH="$bindir:$PATH"
  export CARGO_TARGET_DIR="$out/target"
  # Link against the requested glibc baseline. Compile the bundled C library
  # with GCC, preserving its per-function dispatch on generic x86-64 hosts.
  export CC_x86_64_unknown_linux_gnu=gcc AR_x86_64_unknown_linux_gnu=ar
  export CFLAGS_x86_64_unknown_linux_gnu='-std=c11 -march=x86-64'
  maturin build --release --locked --zig --compatibility manylinux_2_28 \
    --auditwheel check --interpreter "$bindir/python" --out "$out/wheels"
)
wheel=("$out"/wheels/*.whl)
[[ ${#wheel[@]} == 1 && -f "${wheel[0]}" ]]
uv venv --python "$py" "$out/installed"
bin="$out/installed/bin"
uv pip install --only-binary :all: --python "$bin/python" "${wheel[0]}[timeseries]"
uv pip check --python "$bin/python"
cd "$out"
"$bin/python" -IB "$root/scripts/verify_wheel.py" "${wheel[0]}"
"$bin/rastropy" doctor
script="$root/examples/ztf_blocks.py"
input="$root/docs/benchmarks/keller_sample/epochs.csv"
"$bin/python" -IB "$script" "$input" original.csv
"$bin/rastropy" profile --scope bayesian-blocks --json profile.json "$script" "$input" fast.csv
cmp original.csv fast.csv
"$bin/python" -IB "$root/scripts/check_timeseries_wheel.py"
"$bin/python" -IB -m rastropy.benchmark --check "$root/docs/benchmarks/adoption"
uv pip install --only-binary :all: --python "$bin/python" pytest==9.2.0 hypothesis==6.170.29 psutil
"$bin/python" -IB -m pytest --rootdir="$root" -q --tb=short --portable \
  "$root"/tests/test_{event_blocks,measure_blocks,sparse_measures,timeseries_diagnostics}.py \
  "$root"/tests/test_gaussian_pruning.py \
  "$root"/tests/test_{transit_search,short_transit_windows,transit_sparse,transit_finite}.py \
  "$root"/tests/test_{transit_objectives,profile_script,benchmark_script,native_buffers}.py
cd "$out/wheels"
sha256sum *.whl
git -C "$root" diff --exit-code HEAD
