#!/usr/bin/env bash
# No timed worker. Processes differ only by Python version or NumPy CPU dispatch.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
mkdir "${1:?supply a new directory}"
out=$(cd "$1" && pwd -P)
unset VIRTUAL_ENV PYO3_PYTHON PYTHONPATH PYTHONOPTIMIZE UV_PROJECT_ENVIRONMENT
unset RASTROPY_DISABLE_ACCELERATION NPY_DISABLE_CPU_FEATURES NPY_ENABLE_CPU_FEATURES
export PYTHONNOUSERSITE=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
cd "$out"
mkdir records
tag=preview-20261221-c4cadf2
list="$root/docs/releases/$tag/timeseries.txt"
curl --fail --silent --show-error --location \
  "https://github.com/BowangLan/rastropy/releases/download/$tag/timeseries.txt" -o timeseries.txt
cmp timeseries.txt "$list"
abis=(3.12)
if [[ $(uname -m) == x86_64 ]]; then abis+=(3.11); fi
for py in "${abis[@]}";do
    uv venv --python "$py" "env-$py"
    python="$out/env-$py/bin/python"
    uv pip install --python "$python" --only-binary :all: -r timeseries.txt
    uv pip check --python "$python"
    PYTHONPATH="$root" "$python" -BPs -m docs.benchmarks.wise_platform.study "$out/records/$py"
    if [[ $(uname -m) == x86_64 ]];then
        NPY_DISABLE_CPU_FEATURES="X86_V4,AVX512_ICL,AVX512_SPR" \
          PYTHONPATH="$root" "$python" -BPs -m docs.benchmarks.wise_platform.study "$out/records/$py-limited"
    fi
done
