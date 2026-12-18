#!/usr/bin/env bash
set -euo pipefail
tier=$1
out=$(realpath -m "$2")
case "$tier" in medium|large|super) ;; *) exit 2 ;; esac
cd "$(git rev-parse --show-toplevel)"
study=docs/benchmarks/development340
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/site"
git diff --exit-code HEAD -- rust src Cargo.toml Cargo.lock build.rs pyproject.toml uv.lock "$study" benchmarks/lfc_fits.py
uv sync --locked --python 3.12.16 --no-install-project
py="$PWD/.venv/bin/python"
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
.venv/bin/maturin build --locked --release --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
cmp "$out/site/rastropy/_fits_header_copy.py" src/rastropy/_fits_header_copy.py
archive="${LFC_ARCHIVE:-$out/lfc.tar.bz2}"
if [[ ! -e "$archive" ]]; then
    curl -fsSL --proto '=https' --retry 2 'https://zenodo.org/records/3254683/files/example-cryo-LFC.tar.bz2?download=1' -o "$archive" ||
    curl -fsSL --proto '=https' --retry 2 'https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content' -o "$archive"
fi
"$py" -Bs docs/benchmarks/development296/detectors.py "$archive" "$out/frames"
export PYTHONPATH="$PWD"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
