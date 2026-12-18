#!/usr/bin/env bash
set -euo pipefail
job=$1
out=$(realpath -m "$2")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development354
consumer=docs/benchmarks/development266/consumer
case "$job" in guide|detectors) ;; *) exit 2 ;; esac
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir "$out"
git diff --exit-code HEAD
if [[ "$job" = guide ]]; then
  if [[ -n "${PHOTUTILS_GUIDE:-}" ]]; then
    cp "$PHOTUTILS_GUIDE" "$out/aperture.rst"
  else
    curl -fsSL --proto '=https' --retry 3 https://raw.githubusercontent.com/astropy/photutils/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst -o "$out/aperture.rst"
  fi
else
  if [[ -z "${LFC_ARCHIVE:-}" ]]; then
    LFC_ARCHIVE="$out/lfc.tar.bz2"
    curl -fsSL --proto '=https' --retry 2 --max-time 300 'https://zenodo.org/records/3254683/files/example-cryo-LFC.tar.bz2?download=1' -o "$LFC_ARCHIVE" ||
        curl -fsSL --proto '=https' --retry 2 --max-time 300 https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content -o "$LFC_ARCHIVE"
  fi
  python3 -Bs docs/benchmarks/development296/detectors.py "$LFC_ARCHIVE" "$out/frames"
fi
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
py="$out/tools/bin/python"
UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$py"
"$out/tools/bin/maturin" build --locked --release --interpreter "$py" --out "$out/wheels"
uv --no-cache pip install --no-deps --python "$py" --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for name in _image_rendering _image_limits _config __init__; do
  cmp "src/rastropy/$name.py" "$out/site/rastropy/$name.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$out/site:$root" MPLCONFIGDIR="$out/mpl"
if [[ "$job" = guide ]];then
  taskset -c "$cpu" "$out/consumer/bin/python" -Bs "$study/run.py" guide "$out/guide" "$out"
else
  for tier in medium large super;do
    taskset -c "$cpu" "$out/consumer/bin/python" -Bs "$study/run.py" "$tier" "$out/$tier" "$out/frames"
  done
fi
