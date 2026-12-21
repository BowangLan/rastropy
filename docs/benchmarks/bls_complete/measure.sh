#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/bls_complete
out=$(realpath -m "$1")
shard=${2:?Specify shard 0 to 4}
case "$shard" in [0-4]) ;; *) echo "unknown shard" >&2; exit 2;; esac
mode=${3:-measure}
case "$mode" in measure|practice) ;; *) echo "unknown mode" >&2; exit 2;; esac
mkdir "$out" "$out/records"
git diff --exit-code HEAD
git rev-parse HEAD
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS RASTROPY_REQUIRE_BLS_AVX512
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
PYTHONPATH="$root" taskset -c "$cpu" "$py" -BPs -m docs.benchmarks.bls_wide.study | tee "$out/records/hardware.json"
if [[ $mode == measure ]] && ! grep -q '"eligible":true' "$out/records/hardware.json"; then
  echo 'AVX-512F unavailable, no timing'
  exit 0
fi
PYTHONPATH="$root" "$py" -BPs -m docs.benchmarks.bls_wide.bounds
export CARGO_TARGET_DIR="$out/target"
if [[ $mode == measure ]]; then
  lib=$("$py" -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR"))')
  LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" PYO3_PYTHON="$py" \
    RASTROPY_REQUIRE_BLS_AVX512=1 cargo test --lib --release --locked bls:: | tee "$out/records/native.txt"
  grep -F 'bls::unit::wide::tests::every_start_in_full_masks_and_overlapping_tails ... ok' "$out/records/native.txt"
fi
build_wheel() {
  local dest=$1
  shift
  "$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$dest/wheels" "$@"
  uv pip install --no-deps --python "$py" --target "$dest/site" --link-mode copy "$dest"/wheels/*.whl
  cmp "$dest/site/rastropy/"*.so <(unzip -p "$dest/wheels/"*.whl 'rastropy/*.so')
  while read -r file; do
    if [[ "$file" == src/*.py ]]; then
      cmp "$file" "$dest/site/${file#src/}"
    fi
  done < "$study/sources.txt"
}
build_wheel "$out/avx2"
build_wheel "$out/wide" -- --cfg rastropy_bls_wide_trial
args=()
if [[ "$mode" == practice ]]; then args=(--practice); fi
PYTHONPATH="$root" taskset -c "$cpu" "$py" -BPs "$study/run.py" "$out" "$shard" "${args[@]}"
git diff --exit-code HEAD
