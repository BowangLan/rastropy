#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development376
out=$(realpath -m "$1")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
export PYTHONPATH="$root"
if [[ -n "${FITS_IMAGES:-}" ]]; then
    ln -s "$(realpath -e "$FITS_IMAGES")" "$out/inputs"
else
    "$py" -Bs - "$out/inputs" <<'PY'
import sys
from pathlib import Path
from docs.benchmarks.development373.inputs import download
for group in ("m13", "jwst"):
    download(Path(sys.argv[1]), group)
PY
fi
if [[ -n "${LFC_FRAMES:-}" ]]; then
    ln -s "$(realpath -e "$LFC_FRAMES")" "$out/frames"
else
    if [[ -z "${LFC_ARCHIVE:-}" ]]; then
        LFC_ARCHIVE="$out/lfc.tar.bz2"
        curl -fsSL --proto '=https' --retry 2 --max-time 300 'https://zenodo.org/records/3254683/files/example-cryo-LFC.tar.bz2?download=1' -o "$LFC_ARCHIVE" ||
          curl -fsSL --proto '=https' --retry 2 --max-time 300 https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content -o "$LFC_ARCHIVE"
    fi
    "$py" -Bs docs/benchmarks/development296/detectors.py "$LFC_ARCHIVE" "$out/frames"
fi
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$py" -Bs "$study/oracle.py" "$out" >"$out/reference.json"
cmp "$study/reference.json" "$out/reference.json"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for module in src/rastropy/{__init__,_config,_compat,_fits_*}.py; do
    cmp "$module" "$out/site/rastropy/$(basename "$module")"
done
PYTHONPATH="$out/site:$root" taskset -c "$cpu" "$py" -Bs "$study/field_check.py" "$out"
for tier in m13 m13_copy m13_headers stack jwst jwst_copy jwst_headers flags jwst_five vv124 bias6 bias6_copy mean6 all24 all24_copy qc24; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
taskset -c "$cpu" "$py" -Bs "$study/oracle.py" "$out" >"$out/after.json"
cmp "$study/reference.json" "$out/after.json"
git diff --exit-code HEAD
