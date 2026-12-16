#!/usr/bin/env bash
# Use a fresh output directory per task. Run from the repository root.
set -euo pipefail
task=$1
out=$(realpath -m "$2")
mkdir -p "$out"
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development281
profile=docs/benchmarks/development275/consumer
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800 TZ=UTC PYTHONHASHSEED=0 MPLBACKEND=Agg
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$profile" --python "$root/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
case "$task" in
  lens)
    url=https://raw.githubusercontent.com/lenstronomy/lenstronomy-tutorials/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9
    url="$url/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb"
    name=lens.ipynb ;;
  desi|all)
    url=https://data.desi.lbl.gov/public/dr1/vac/dr1/full-shape-cosmo-params/v1.0/cobaya/base
    url="$url/desi-reptvelocileptors-fs-bao-all_schoneberg2024-bbn_planck2018-ns10/chain.1.txt"
    name=chain.1.txt ;;
  sdss)
    url=https://das.sdss.org/va/qsocat/dr7qso.dat.gz
    name=sdss-dr7qso.dat.gz ;;
  *) exit 2 ;;
esac
if [[ -n "$name" && ! -f "$out/$name" ]]; then
  curl --proto '=https' -fLsS --retry 3 --max-time 600 "$url" -o "$out/$name"
fi
export MPLCONFIGDIR="$out/mpl" PYTHONPATH="$root:$root/docs/benchmarks/development280"
exec taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/driver.py" "$task" "$out"
