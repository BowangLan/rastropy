#!/usr/bin/env bash
# Run from the root of a clean checkout. Pass a new output path, and
# optionally a verified LFC archive and Photutils guide already on disk.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development296
consumer=docs/benchmarks/development266/consumer
out=$(realpath -m "$1")
mkdir "$out"
unset PYTHONPATH UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION PYTHONOPTIMIZE PYO3_PYTHON
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 MPLBACKEND=Agg PYTHONHASHSEED=0 TZ=UTC SOURCE_DATE_EPOCH=1483228800
export MPLCONFIGDIR="$out/mpl"
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
git diff --exit-code HEAD -- src rust examples benchmarks "$study" "$consumer" Cargo.toml Cargo.lock
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$out/tools/bin/python"
py="$out/consumer/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$out/tools/bin/python" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
export PYTHONPATH="$out/site:$root"
if [[ -n "${3:-}" ]]; then
    cp "$3" "$out/aperture.rst"
else
    curl -fsSL --proto '=https' --retry 3 https://raw.githubusercontent.com/astropy/photutils/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst -o "$out/aperture.rst"
fi
taskset -c "$cpu" "$py" -Bs "$study/run.py" guide "$out/guide" "$out"
if [[ "${GUIDE_ONLY:-0}" == 1 ]]; then exit 0; fi
if [[ -n "${2:-}" ]]; then
    archive=$2
else
    archive="$out/lfc.tar.bz2"
    curl -fsSL --proto '=https' --retry 3 https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content -o "$archive"
fi
"$py" -Bs "$study/detectors.py" "$archive" "$out/frames"
for task in medium large super overscan bitmap; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$task" "$out/$task" "$out/frames"
done
