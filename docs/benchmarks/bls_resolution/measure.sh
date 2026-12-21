#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
mkdir "$out"
if [[ "$2" != practice ]]; then git diff --exit-code HEAD; fi
git rev-parse HEAD
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
wheel=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
release=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd
curl -fsSL --retry 2 "$release/$wheel" -o "$out/$wheel"
echo "27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c  $out/$wheel" | sha256sum -c -
uv pip install --python "$py" --target "$out/site" --link-mode copy --no-deps "$out/$wheel"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
taskset -c "$cpu" "$py" -BPs -m docs.benchmarks.bls_resolution.run "$out" "$2"
if [[ "$2" != practice ]]; then git diff --exit-code HEAD; fi
