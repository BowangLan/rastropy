#!/usr/bin/env bash
# Run on Linux in a full Git clone. Use a new output directory per experiment.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
mode=$2
study=docs/benchmarks/development307
prior=5a9c1a762f40177a11afa7b2b236da4d72b1f1d8
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=${CPU:-$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')}
mkdir -p "$out"

build(){
  uv sync --locked --python 3.12.16 --no-install-project --extra benchmark-data
  mkdir "$out/old-src"
  git archive "$prior" Cargo.toml Cargo.lock build.rs rust src README.md pyproject.toml LICENSE |
    tar xf - -C "$out/old-src"
  cmp "$out/old-src/Cargo.lock" Cargo.lock
  cmp "$out/old-src/Cargo.toml" Cargo.toml
  cmp "$out/old-src/build.rs" build.rs
  cmp "$out/old-src/rust/src/short_stack_mad.rs" rust/src/short_stack_mad.rs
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
  sha256sum "$0" "$study/run.py" "$out/old-src/rust/src/geometry.rs" rust/src/geometry.rs
}

if [[ ! -e "$out/ready" ]]; then build; fi
test "$(cat "$out/ready")" = "$(git rev-parse HEAD)"
case "$mode" in
  medium|large|super) ;;
  *) echo "Expected medium, large or super" >&2; exit 1 ;;
esac
export PYTHONPATH="$root"
export NUMEXPR_MAX_THREADS=1
taskset -c "$cpu" "$root/.venv/bin/python" -B "$study/run.py" "$out" "$mode" "${ZTF_DIR:-$out/inputs}"
