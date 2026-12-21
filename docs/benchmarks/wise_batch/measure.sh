#!/usr/bin/env bash
# Use the new, pinned public full wheel on the original Linux x86-64 stack.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
group=${2:?supply hosts or injections}
case "$group" in hosts|injections) ;; *) echo "unknown sample" >&2; exit 2;; esac
args=()
case "${3:-full}" in full) ;; practice) args=(--practice);; *) echo "unknown mode" >&2; exit 2;; esac
mkdir "${1:?supply a new directory}"
work=$(cd "$1" && pwd -P)
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT VIRTUAL_ENV
unset RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 TZ=UTC SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 MPLBACKEND=Agg
export MPLCONFIGDIR="$work/mpl"
tag=preview-20261221-c4cadf2
url="https://github.com/BowangLan/rastropy/releases/download/$tag"
wheel=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
cd "$work"
for f in SHA256SUMS timeseries.txt builds.json; do
  curl -fsSL "$url/$f" -o "$f"
  cmp "$f" "$root/docs/releases/$tag/$f"
done
curl -fsSL "$url/$wheel" -o "$wheel"
awk -v w="$wheel" '$2 == w || $2 == "timeseries.txt" || $2 == "builds.json"' SHA256SUMS > chosen
test "$(wc -l <chosen)" -eq 3
sha256sum --check chosen
uv venv --python 3.12.16
uv pip install --only-binary :all: -r timeseries.txt astropy==7.2.4 numpy==2.5.5
uv pip check
.venv/bin/rastropy doctor --probe
git -C "$root" diff --exit-code HEAD
cpu=$(.venv/bin/python -IS -c 'import os;print(min(os.sched_getaffinity(0)))')
PYTHONPATH="$root" taskset -c "$cpu" .venv/bin/python -BPs -m \
  docs.benchmarks.wise_batch.run "$work/records" "$work/$wheel" "$group" "${args[@]}"
git -C "$root" diff --exit-code HEAD
