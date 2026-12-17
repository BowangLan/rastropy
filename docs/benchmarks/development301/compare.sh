#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development301
consumer=docs/benchmarks/development266/consumer
out=$(realpath -m "$1")
unset NPY_DISABLE_CPU_FEATURES PYTHONOPTIMIZE PYTHONPATH RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT PYO3_PYTHON
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD -- src rust build.rs Cargo.toml Cargo.lock uv.lock pyproject.toml "$study" "$consumer" examples/m67_artificial_stars.py
mkdir -p "$out"
test ! -e "$out/site"
file=spectrum.fits
url=https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits
if [[ ! -f "$out/$file" ]]; then
    curl -fsSL --retry 3 --proto '=https' --max-time 150 "$url" -o "$out/$file"
fi
file=M6707HH.fits
url=https://raw.githubusercontent.com/astropy/photutils-datasets/8c97b4fa3a6c9e6ea072faeed2d49a20585658ba/data/M6707HH.fits
if [[ ! -f "$out/$file" ]]; then
    curl -fsSL --retry 3 --proto '=https' --max-time 150 "$url" -o "$out/$file"
fi
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$out/tools/bin/python"
py="$out/consumer/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _quadrature _config _table_scope __init__; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$out/site:$root"
taskset -c "$cpu" "$py" -Bs "$study/compare_cpu.py" "$out" default
NPY_DISABLE_CPU_FEATURES=X86_V4 taskset -c "$cpu" "$py" -Bs "$study/compare_cpu.py" "$out" reduced
