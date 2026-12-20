#!/usr/bin/env bash
# Linux x86-64. Give each tier a new directory.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development359
prior=3101479c3d841a9a0bc617160906099b3e6989fa
case "$1" in medium|large|super) ;; *) exit 2 ;; esac
out=$(realpath -m "$2")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
input=${SDSS_SUPERSET:-"$out/Superset_DR12Q.fits"}
if [[ -z "${SDSS_SUPERSET:-}" ]]; then
    python3 -IS docs/benchmarks/development357/download.py dr12/boss/qso/DR12Q/Superset_DR12Q.fits \
        115951680 "$out"
fi
echo "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84  $input" | sha256sum -c -
mkdir "$out/previous"
git archive "$prior" Cargo.toml Cargo.lock build.rs src rust pyproject.toml uv.lock README.md LICENSE |
    tar -xf - -C "$out/previous"
cmp "$out/previous/uv.lock" uv.lock
cmp "$out/previous/src/rastropy/stats/jackknife.py" src/rastropy/stats/jackknife.py
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
py="$out/tools/bin/python"
rustc --version --verbose
# The Rust test executable links libpython from the uv interpreter.
python_lib=$("$py" -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR"))')
LD_LIBRARY_PATH="$python_lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
    PYO3_PYTHON="$py" cargo test --locked --lib jackknife
for arm in prior current; do
    base="$root"
    if [[ "$arm" = prior ]]; then base="$out/previous"; fi
    wheels="$out/wheel-$arm"
    ( cd "$base" && "$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$wheels" )
    uv --no-cache pip install --no-deps --python "$py" --target "$out/$arm" "$wheels/"*.whl
    cmp "$out/$arm/rastropy/"*.so <(unzip -p "$wheels/"*.whl 'rastropy/*.so')
    cmp "$out/$arm/rastropy/stats/jackknife.py" src/rastropy/stats/jackknife.py
    sha256sum "$wheels/"*.whl "$out/$arm/rastropy/"*.so
done
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -B "$study/run.py" "$out" "$1" "$input"
