#!/usr/bin/env bash
# Supply a tier and a new output directory.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development311
consumer=docs/benchmarks/development269/consumer
tier=$1
out=$(realpath -m "$2")
case "$tier" in medium|large|super) ;; *) exit 2 ;; esac
mkdir "$out"
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD
prior=40165eecdaeeae1048e06edaa0ce46b1e8dc512b
guide=743cc8066f5260f944bfd50dad56dee4de05727d
atlas=a4b82afb9b8337309500cc6892267709d8d50b4e
for revision in "$prior" "$guide" "$atlas"; do
    if ! git cat-file -e "$revision^{commit}" 2>/dev/null; then
        git fetch --no-tags --depth=1 https://github.com/BowangLan/rastropy.git "$revision"
    fi
done
mkdir "$out/inputs" "$out/old"
for file in sia.xml guide.rst; do git cat-file blob "$guide:$file" > "$out/inputs/$file"; done
for i in {0..7}; do git cat-file blob "$atlas:$i.fits.gz" > "$out/inputs/$i.fits.gz"; done
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$out/tools/bin/python"
py="$out/consumer/bin/python"
PYTHONPATH="$root" "$py" -Bs -m benchmarks.m17 "$out/inputs" --download
git archive "$prior" Cargo.toml Cargo.lock build.rs rust src README.md pyproject.toml LICENSE |
    tar xf - -C "$out/old"
git diff --exit-code "$prior" HEAD -- Cargo.toml Cargo.lock build.rs pyproject.toml rust src \
    ':(exclude)src/rastropy/wcs/_mapping.py' ':(exclude)src/rastropy/wcs/_sample.py' \
    ':(exclude)rust/src/wcs_cache.rs' ':(exclude)rust/src/wcs_sample.rs'
for arm in previous current; do
    src="$root"
    if [[ $arm == previous ]]; then src="$out/old"; fi
    (cd "$src" && "$out/tools/bin/maturin" build --locked --release \
        --interpreter "$py" --out "$out/wheel-$arm")
    uv --no-cache pip install --python "$py" --target "$out/$arm" --link-mode copy \
        --no-deps "$out/wheel-$arm/"*.whl
    cmp "$out/$arm/rastropy/"*.so <(unzip -p "$out/wheel-$arm/"*.whl 'rastropy/*.so')
    for file in _mapping _grid _sample _header _reuse; do
        cmp "$src/src/rastropy/wcs/$file.py" "$out/$arm/rastropy/wcs/$file.py"
    done
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
