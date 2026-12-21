#!/usr/bin/env bash
# Run from the checkout. A failed check leaves no published artifact.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
py=${1:?Specify Python 3.11, 3.12 or 3.13}
case "$py" in 3.11|3.12|3.13) ;; *) echo "Unsupported Python" >&2; exit 2;; esac
edition=${3:-full}
case "$edition" in full|--astropy8) ;; *) echo "Unsupported build" >&2; exit 2;; esac
system=$(uname -s)
arch=$(uname -m)
case "$system $arch" in
  'Linux x86_64'|'Linux aarch64'|'Darwin arm64') ;;
  *) echo "Unsupported platform" >&2; exit 2;;
esac
mkdir "${2:?Specify a new output directory}"
out=$(cd "$2" && pwd -P)
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export SOURCE_DATE_EPOCH=1483228800 PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
uv --version
rustc --version
cc --version
git rev-parse HEAD
uv lock --check
uv venv --python "$py" "$out/tools"
bindir="$out/tools/bin"
build=(maturin==1.16.0)
if [[ "$system" = Linux ]]; then build+=(ziglang==0.14.1); fi
uv pip install --only-binary :all: --python "$bindir/python" "${build[@]}"
project="$root"
if [[ $edition == --astropy8 ]]; then
  project="$out/astropy8"
  "$bindir/python" -IB "$root/scripts/astropy8/stage.py" "$project"
  uv lock --check --directory "$project"
fi
"$bindir/python" -IB "$project/scripts/build_sdist.py" --out-dir "$out/sdist"
mkdir "$out/source"
tar -xzf "$out"/sdist/*.tar.gz -C "$out/source"
(
  cd "$out"/source/rastropy-*
  export PATH="$bindir:$PATH"
  export CARGO_TARGET_DIR="$out/target"
  flags=(--release --locked --interpreter "$bindir/python" --out "$out/wheels")
  if [[ "$system" = Linux ]]; then
    # Use the system C compiler for libdeflate. Link against the specified glibc baseline.
    if [[ "$arch" = aarch64 ]]; then
      export CC_aarch64_unknown_linux_gnu=gcc AR_aarch64_unknown_linux_gnu=ar
      # libdeflate opens /proc/self/auxv with O_CLOEXEC on ARM Linux.
      export CFLAGS_aarch64_unknown_linux_gnu='-std=c11 -D_POSIX_C_SOURCE=200809L -march=armv8-a'
    else
      export CC_x86_64_unknown_linux_gnu=gcc AR_x86_64_unknown_linux_gnu=ar
      export CFLAGS_x86_64_unknown_linux_gnu='-std=c11 -march=x86-64'
    fi
    flags+=(--zig --compatibility manylinux_2_28 --auditwheel check)
  else
    export MACOSX_DEPLOYMENT_TARGET=11.0
  fi
  maturin build "${flags[@]}"
)
wheel=("$out"/wheels/*.whl)
[[ ${#wheel[@]} == 1 && -f "${wheel[0]}" ]]
uv venv --python "$py" "$out/installed"
bin="$out/installed/bin"
uv pip install --only-binary :all: --python "$bin/python" "${wheel[0]}[timeseries]"
uv pip check --python "$bin/python"
cd "$out"
"$bin/python" -IB "$project/scripts/verify_wheel.py" "${wheel[0]}"
"$bin/rastropy" doctor --probe
"$bin/rastropy" demo --out "$out/demo"
"$bin/rastropy" demo --check "$out/demo"
cp "$out/demo/timings.json" "$out/wheels/demo.json"
"$bin/python" -IS - "$out/wheels/demo.json" <<'PY'
from pathlib import Path
import hashlib, json, sys
raw = Path(sys.argv[1]).read_bytes()
doc = json.loads(raw)
assert doc["format"] == 2
assert len(doc["methods"]["blocks"]["visits"]) == 128
assert len(doc["methods"]["eclipse"]["visits"]) == 32
print("LOCAL_DEMO_SHA256", hashlib.sha256(raw).hexdigest())
PY
PYTHONPATH="$root" "$bin/python" -BPs -m scripts.check_preview_routes \
  "${wheel[0]}" "$out/wheels/routes.json"
script="$root/examples/ztf_blocks.py"
input="$root/docs/benchmarks/keller_sample/epochs.csv"
"$bin/python" -IB "$script" "$input" original.csv
"$bin/rastropy" profile --scope bayesian-blocks --json profile.json "$script" "$input" fast.csv
cmp original.csv fast.csv
"$bin/python" -IB "$root/scripts/check_timeseries_wheel.py"
if [[ $edition == --astropy8 ]]; then
  PYTHONPATH="$root" "$bin/python" -BPs -m docs.benchmarks.astropy8_replay.probe \
    "${wheel[0]}" "$out/wheels/probe.json"
elif [[ "$arch" != x86_64 ]]; then
  check="$root/docs/benchmarks/arm_timeseries"
  "$bin/python" -IB "$check/probe.py" probe.json
  "$bin/python" -IB "$check/accepted.py"
fi
"$bin/python" -IB -m rastropy.benchmark --check "$root/docs/benchmarks/adoption"
uv pip install --only-binary :all: --python "$bin/python" pytest==9.2.0 hypothesis==6.170.29 psutil
tests=(event_blocks measure_blocks sparse_measures timeseries_diagnostics timeseries_arm timeseries_demo
       gaussian_pruning block_bindings transit_search short_transit_windows transit_sparse
       transit_finite transit_extremes transit_objectives weighted_bls profile_script benchmark_script)
if [[ "$arch" = x86_64 ]]; then
  tests+=(transit_unit_screen)
  if [[ $edition == full ]]; then tests+=(native_buffers); fi
fi
files=()
for suite in "${tests[@]}"; do files+=("$root/tests/test_$suite.py"); done
if [[ $edition == --astropy8 ]]; then
  files+=("$root/scripts/astropy8/test_installed.py")
  if [[ "$arch" = x86_64 ]]; then
    # The full build also has positive dispatch tests for cosmology,
    # convolution and Quantity. Only its native extension ships here.
    for name in every_native_input_array_is_checked_before_forming_a_slice \
                native_buffer_inventory_covers_all_exported_array_bindings \
                every_native_binding_accepts_readonly_snapshots_without_input_mutation; do
      files+=("$root/tests/test_native_buffers.py::test_$name")
    done
  fi
fi
"$bin/python" -IB -m pytest --rootdir="$root" -q --tb=short --portable -p no:cacheprovider \
  "${files[@]}"
"$bin/python" -IS - "${wheel[0]}" <<'PY'
import hashlib, sys
from pathlib import Path
path = Path(sys.argv[1])
print(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
PY
git -C "$root" diff --exit-code HEAD
