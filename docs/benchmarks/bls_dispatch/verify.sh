#!/usr/bin/env bash
# Run all checks on both capable and non-capable x86-64 hosts.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "${1:?supply a fresh output path}")
mkdir "$out" "$out/records"
dest="$out/records"
source_args=()
if [[ "${2:-}" != "--development" ]]; then
  source_args=(--revision "$(git rev-parse HEAD)")
  git diff --exit-code HEAD
fi
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS RASTROPY_REQUIRE_BLS_AVX512
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
run_python() {
  PYTHONPATH="$root" taskset -c "$cpu" "$py" -BPs -W error -m "$@"
}
run_python docs.benchmarks.bls_wide.study | tee "$dest/hardware.json"
run_python docs.benchmarks.bls_wide.bounds
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$out/target}"
if grep -q '"eligible":true' "$dest/hardware.json"; then
  export RASTROPY_REQUIRE_BLS_AVX512=1
fi
lib=$("$py" -c 'import sysconfig;print(sysconfig.get_config_var("LIBDIR"))')
LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" PYO3_PYTHON="$py" \
  cargo test --lib --release --locked bls:: | tee "$dest/native.txt"
grep -F 'bls::unit::wide::tests::weighted_dispatch_only ... ok' "$dest/native.txt"
run_python docs.benchmarks.bls_dispatch.worker stock "$out" "$dest/stock.json"

check_wheel() {
  local mode=$1
  shift
  local site="$out/$mode/site"
  "$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/$mode/wheels" "$@"
  uv pip install --no-deps --python "$py" --target "$site" --link-mode copy "$out/$mode/wheels/"*.whl
  PYTHONPATH="$site:$root" taskset -c "$cpu" "$py" -BPs -W error -m docs.benchmarks.bls_dispatch.worker \
    "$mode" "$site" "$dest/$mode.json"
}
check_wheel standard
check_wheel counted -- --cfg rastropy_bls_wide_trial
run_python docs.benchmarks.bls_dispatch.record "$dest" "${source_args[@]}"
if [[ "${2:-}" != "--development" ]]; then
  git diff --exit-code HEAD
fi
