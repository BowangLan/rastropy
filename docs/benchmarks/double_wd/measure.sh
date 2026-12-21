#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "${1:?new directory}")
part=${2:?zero-based source number}
mode=${3:-full}
case "$part" in [0-6]) ;; *) exit 2 ;; esac
case "$mode" in full) git diff --exit-code HEAD ;; practice) ;; *) exit 2 ;; esac
mkdir "$out" "$out/records"
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
name=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
file="$out/$name"
if [[ -n "${4:-}" ]]; then
  cp "$4" "$file"
else
  url=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964
  curl --fail --silent --show-error --location "$url/$name" -o "$file"
fi
echo "8941a144101c3d65a2e0ad97647442e661bc533349b17139bfdb07ea907bac8a  $file" | sha256sum -c -
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
uv pip install --python "$py" --only-binary :all: --no-deps "$file"
uv pip check --python "$py"
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
dest="$out/records/$mode$part.jsonl"
PYTHONPATH="$root" taskset -c "$cpu" "$py" -BPs -m docs.benchmarks.double_wd.run \
  "$dest" "$part" "$mode" "$file"
if [[ "$mode" == full ]]; then git diff --exit-code HEAD; fi
