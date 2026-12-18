#!/usr/bin/env bash
# Run on Linux in a full Git clone. Use a new output directory per experiment.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
mode=$2
# Retain the original timing workers and schedules.
study=docs/benchmarks/development278
selection=docs/benchmarks/development283
prior=64809885072d1ae11c61fb9583d5b7ff34af35ec
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=${CPU:-$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')}
mkdir "$out"

build(){
  uv sync --locked --python 3.12.16 --extra benchmark-data --no-install-project
  mkdir "$out/old-src"
  git archive "$prior" Cargo.toml Cargo.lock build.rs rust src README.md pyproject.toml LICENSE |
    tar xf - -C "$out/old-src"
  git diff --exit-code "$prior" HEAD -- rust src Cargo.toml Cargo.lock build.rs uv.lock pyproject.toml \
    ':(exclude)rust/src/bls.rs' ':(exclude)rust/src/bls/short.rs'
  git diff --exit-code HEAD -- rust src Cargo.toml Cargo.lock build.rs uv.lock pyproject.toml benchmarks "$study" "$selection" docs/benchmarks/development355
  test "$(git rev-parse HEAD:rust/src/bls/short.rs)" = "$(git hash-object rust/src/bls/short.rs)"
  grep -qw avx2 /proc/cpuinfo
  .venv/bin/python -B -c 'import numpy,astropy; print(numpy.__version__,astropy.__version__)'
  cmp "$out/old-src/Cargo.lock" Cargo.lock
  cmp "$out/old-src/Cargo.toml" Cargo.toml
  cmp "$out/old-src/build.rs" build.rs
  cmp "$out/old-src/src/rastropy/_bls_scope.py" src/rastropy/_bls_scope.py
  test "$(git rev-parse HEAD:rust/src/bls.rs)" = "$(git hash-object rust/src/bls.rs)"
  for arm in previous current; do
    src="$root"
    if [[ $arm == previous ]]; then src="$out/old-src"; fi
    (cd "$src" && "$root/.venv/bin/maturin" build --locked --release \
       --interpreter "$root/.venv/bin/python" --out "$out/wheel-$arm")
    uv --no-cache pip install --no-deps --link-mode copy \
       --target "$out/$arm" "$out/wheel-$arm/"*.whl
    cmp "$out/$arm/rastropy/"*.so <(unzip -p "$out/wheel-$arm/"*.whl 'rastropy/*.so')
  done
  git rev-parse HEAD > "$out/ready"
  sha256sum "$0" "$study/run.py" "$out/old-src/rust/src/bls.rs" rust/src/bls.rs
}

build
test "$(cat "$out/ready")" = "$(git rev-parse HEAD)"
export PYTHONPATH="$root"
case "$mode" in
  build) ;;
  ztf)
    file=${ZTF_FILE:-$out/ztf.parquet}
    if [[ ! -e $file ]]; then
      url=$(.venv/bin/python -c 'from benchmarks.ztf import PINNED_REFERENCE as p;print(p["url"])')
      curl --proto '=https' -fsSL --retry 2 "$url" -o "$file"
    fi
    taskset -c "$cpu" .venv/bin/python -B "$study/run.py" "$out" ztf "$file"
    ;;
  holdout)
    export PYTHONPATH="$root:$root/$study"
    .venv/bin/python -B "$selection/candidates.py" "${CACHE:-$out/data}" "$out/selected.npz"
    cmp "$out/selected.json" "$selection/targets.json"
    taskset -c "$cpu" .venv/bin/python -B "$selection/holdout.py" "$out"
    ;;
  *) echo "Expected build, ztf or holdout" >&2; exit 1 ;;
esac
if [[ $mode != build ]]; then
  taskset -c "$cpu" .venv/bin/python -B docs/benchmarks/development355/seal.py "$out" "$mode" "$prior"
fi
