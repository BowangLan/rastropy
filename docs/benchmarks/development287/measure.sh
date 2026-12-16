#!/usr/bin/env bash
# Run on Linux in a full Git clone. Use a new output directory per experiment.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
mode=$2
study=docs/benchmarks/development287
consumer=docs/benchmarks/development267/consumer
prior=a652d3306e416748dc41821b02c20bf025d2ce24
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
  diff -r --exclude=spatial_median --exclude=spatial_median.rs --exclude=lib.rs "$out/old-src/rust" rust
  cmp "$out/old-src/Cargo.lock" Cargo.lock
  cmp "$out/old-src/Cargo.toml" Cargo.toml
  cmp "$out/old-src/build.rs" build.rs
  cmp "$out/old-src/src/rastropy/_uncertainty.py" src/rastropy/_uncertainty.py
  test "$(git rev-parse HEAD:rust/src/spatial_median.rs)" = "$(git hash-object rust/src/spatial_median.rs)"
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
  sha256sum "$0" "$study/run.py" "$out/old-src/rust/src/spatial_median.rs" rust/src/spatial_median.rs
}

if [[ ! -e "$out/ready" ]]; then build; fi
test "$(cat "$out/ready")" = "$(git rev-parse HEAD)"
export PYTHONPATH="$root"
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
python="$consumer/.venv/bin/python"
case "$mode" in
  guide)
    file="$out/reduction_toolbox.rst"
    curl --proto '=https' -fsSL --retry 2 \
      https://raw.githubusercontent.com/astropy/ccdproc/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst \
      -o "$file"
    ;;
  medium|large|super)
    file=${LFC_FRAME:-$out/ccd.043.0.fits}
    if [[ ! -e "$file" ]]; then
      [[ "$file" == "$out/ccd.043.0.fits" ]]
      archive="$out/lfc.tar.bz2"
      curl --proto '=https' -fsSL --retry 2 \
        'https://zenodo.org/records/3254683/files/example-cryo-LFC.tar.bz2?download=1' -o "$archive" ||
        curl --proto '=https' -fsSL --retry 2 \
          https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content -o "$archive"
      "$python" -B docs/benchmarks/development267/frame.py "$archive" "$file"
    fi
    ;;
  *) echo "Expected guide, medium, large or super" >&2; exit 1 ;;
esac
taskset -c "$cpu" "$python" -B "$study/run.py" "$out" "$mode" "$file"
