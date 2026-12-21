#!/usr/bin/env bash
# Use the exact wheel for both the native fit and the unmodified Astropy comparison.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "${1:?new output directory}")
group=${2:?known or field}
part=${3:?job number}
case "$group-$part" in known-[0-4]|field-[0-7]) ;; *) echo "unknown job" >&2; exit 2 ;; esac
args=()
case "${4:-full}" in
  practice) args+=(--practice) ;;
  full) git diff --exit-code HEAD ;;
  *) exit 2 ;;
esac
mkdir "$out" "$out/records"
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
name=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
file="$out/$name"
if [[ -n "${5:-}" ]]; then
  cp "$5" "$file"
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
dest="$out/records/$group$part.jsonl"
PYTHONPATH="$root" taskset -c "$cpu" "$py" -BPs -m docs.benchmarks.half_orbit.run \
  "$dest" "$group" "$part" "$file" "${args[@]}"
if [[ "${4:-full}" == full ]]; then git diff --exit-code HEAD; fi
