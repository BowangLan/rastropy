#!/usr/bin/env bash
# Run on Linux in a full Git clone. Use a new output directory per experiment.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
mode=$2
study=docs/benchmarks/development286
consumer=docs/benchmarks/development269/consumer
prior=5c43ce132953e2b4869623c49e925da6426c9a9f
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=${CPU:-$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')}
mkdir -p "$out"

build(){
  uv sync --locked --python 3.12.16 --no-install-project
  mkdir "$out/old-src"
  git archive "$prior" Cargo.toml Cargo.lock build.rs rust src README.md pyproject.toml LICENSE |
    tar xf - -C "$out/old-src"
  diff -r --exclude=geometry.rs --exclude=lib.rs "$out/old-src/rust" rust
  cmp "$out/old-src/rust/src/wcs_cache.rs" rust/src/wcs_cache.rs
  cmp "$out/old-src/Cargo.lock" Cargo.lock
  cmp "$out/old-src/Cargo.toml" Cargo.toml
  cmp "$out/old-src/build.rs" build.rs
  cmp "$out/old-src/src/rastropy/wcs/_reuse.py" src/rastropy/wcs/_reuse.py
  test "$(git rev-parse HEAD:rust/src/geometry.rs)" = "$(git hash-object rust/src/geometry.rs)"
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
export PYTHONPATH="$root"
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
python="$consumer/.venv/bin/python"
case "$mode" in
  medium|large|super) ;;
  *) echo "Expected medium, large or super" >&2; exit 1 ;;
esac
inputs=${M17_INPUTS:-"$out/inputs"}
export MPLCONFIGDIR="$out/mpl"
"$python" -sB -m benchmarks.m17 "$inputs" --download
taskset -c "$cpu" "$python" -sB "$study/run.py" "$out" "$inputs" "$mode"
