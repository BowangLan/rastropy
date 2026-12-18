#!/usr/bin/env bash
set -euo pipefail
tier=$1
out=$(realpath -m "$2")
case "$tier" in medium|large|super) ;; *) exit 2 ;; esac
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development315
radio=docs/benchmarks/development264/radio
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/site"
git diff --exit-code HEAD -- rust src build.rs Cargo.toml Cargo.lock pyproject.toml uv.lock "$study" "$radio" examples/hi4pi_smooth.py
if [[ ! -e $out/hi4pi.fits ]]; then
    curl --proto '=https' --retry 3 --max-time 300 -fsSL \
        https://raw.githubusercontent.com/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits \
        -o "$out/hi4pi.fits"
fi
echo "010d3ef026fa9c363f1b7c5cb4fe13b91587128f40066af57eac2ec6fbf946a7  $out/hi4pi.fits" | sha256sum -c -
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$radio" --python 3.12.16
py="$root/$radio/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
export MPLCONFIGDIR="$out/mpl" PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
