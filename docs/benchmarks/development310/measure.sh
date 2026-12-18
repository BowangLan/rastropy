#!/usr/bin/env bash
# Run on Linux in a full Git clone. Use a new output directory per experiment.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
study=docs/benchmarks/development310
consumer=docs/benchmarks/development279/consumer
prior=fc711eef48cd57051ff62a2a1465ad7b260c2ff8
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpus=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
mkdir -p "$out"

build(){
  uv sync --locked --python 3.12.16 --extra benchmark-data --no-install-project
  mkdir "$out/old-src"
  git archive "$prior" Cargo.toml Cargo.lock build.rs rust src README.md pyproject.toml LICENSE |
    tar xf - -C "$out/old-src"
  diff -r --exclude=geometry.rs --exclude=lib.rs "$out/old-src/rust" rust
  cmp "$out/old-src/rust/src/lib.rs" <(sed '/wrap_pyfunction!(geometry::cartesian_translate,/d' rust/src/lib.rs)
  cmp "$out/old-src/Cargo.lock" Cargo.lock
  cmp "$out/old-src/Cargo.toml" Cargo.toml
  cmp "$out/old-src/build.rs" build.rs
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
}

if [[ ! -e "$out/ready" ]]; then build; fi
test "$(cat "$out/ready")" = "$(git rev-parse HEAD)"
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
mkdir -p "$out/inputs" "$out/config" "$out/mpl" "$out/cache"
file=AIA20110607_063302_0171_lowres.fits
if [[ ! -f $out/inputs/$file ]]; then
  curl --proto '=https' -fLsS --retry 2 \
    "https://media.githubusercontent.com/media/sunpy/data/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/$file" -o "$out/inputs/$file"
fi
if [[ ! -f $out/inputs/example.py ]]; then
  curl --proto '=https' -fLsS --retry 2 \
    https://raw.githubusercontent.com/sunpy/sunpy/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py \
    -o "$out/inputs/example.py"
fi
printf '[downloads]\nsample_dir = %s\n' "$out/inputs" > "$out/config/sunpyrc"
export MPLCONFIGDIR="$out/mpl" SUNPY_CONFIGDIR="$out/config" XDG_CACHE_HOME="$out/cache"
export PYTHONPATH="$root"
python="$consumer/.venv/bin/python"
taskset -c "$cpus" "$python" -sB "$study/worker.py" "$out" prepare
taskset -c "$cpus" "$python" -sB "$study/run.py" "$out"
