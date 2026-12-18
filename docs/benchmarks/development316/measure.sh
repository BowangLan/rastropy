#!/usr/bin/env bash
set -euo pipefail
tier=$1
out=$(realpath -m "$2")
case "$tier" in guide|medium|large|super) ;; *) exit 2 ;; esac
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development316
consumer=docs/benchmarks/development268/consumer
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/site"
git diff --exit-code HEAD -- rust src build.rs Cargo.toml Cargo.lock pyproject.toml uv.lock "$study" "$consumer" benchmarks/spectroscopy.py
fetch() {
    if [[ ! -e "$out/$1" ]]; then
        curl --proto '=https' --retry 3 --max-time 480 -fsSL "$2" -o "$out/$1"
    fi
    echo "$3  $out/$1" | sha256sum -c -
}
if [[ $tier == guide ]]; then
    fetch index.rst https://raw.githubusercontent.com/astropy/specutils/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst de9b265529223f006983d32dc57444ee2d783aea109ae5d9debaa7eb996e62a0
    fetch spec.fits https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits 6956775a6d003ffe13c9dd75d5e961209720b4ca7af057b8c9fb4a391337212c
else
    fetch solar https://www.astro.physik.uni-goettingen.de/research/flux_atlas/solar_atlas_V1_405-1065 982f72b71d2f48c657cb799d1058cc12a9735b0d9141e44a2084ca6f1a17b88b
fi
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$consumer" --python 3.12.16
py="$root/$consumer/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
export MPLCONFIGDIR="$out/mpl" PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
