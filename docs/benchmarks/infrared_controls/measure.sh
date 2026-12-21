#!/usr/bin/env bash
# One hosted machine, the public binary and a new directory.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
mkdir "${1:?supply a new directory}"
work=$(cd "$1" && pwd -P)
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT VIRTUAL_ENV
unset RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 MPLBACKEND=Agg
export MPLCONFIGDIR="$work/mpl"
tag=preview-20261221-b6811fd
url="https://github.com/BowangLan/rastropy/releases/download/$tag"
wheel=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
cd "$work"
for f in SHA256SUMS timeseries.txt; do
  curl -fsSL "$url/$f" -o "$f"
  cmp "$f" "$root/docs/releases/$tag/$f"
done
curl -fsSL "$url/$wheel" -o "$wheel"
echo "27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c  $wheel" | sha256sum -c -
uv venv --python 3.12.16
uv pip install --only-binary :all: -r timeseries.txt astropy==7.2.4 numpy==2.5.5
uv pip check
git -C "$root" diff --exit-code HEAD
cpu=$(.venv/bin/python -IS -c 'import os;print(min(os.sched_getaffinity(0)))')
PYTHONPATH="$root" taskset -c "$cpu" .venv/bin/python -BPs -m \
  docs.benchmarks.infrared_controls.run "$work/records" "$work/$wheel"
git -C "$root" diff --exit-code HEAD
