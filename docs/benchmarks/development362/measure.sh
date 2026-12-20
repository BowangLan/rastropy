#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development362
tier=$1
case "$tier" in
    medium|large|super) ;;
    *) exit 2 ;;
esac
out=$(realpath -m "$2")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
if [[ -n "${LEGACY_DR9:-}" ]]; then
    source_dir=$(realpath "$LEGACY_DR9")
else
    source_dir="$out/source"
    mkdir "$source_dir"
    base="https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep"
    stem="sweep-180p045-190p050"
    for rel in "9.0/$stem.fits" "9.1-photo-z/$stem-pz.fits"; do
        curl -fsSL --proto '=https' --retry 3 --max-time 900 "$base/$rel" -o "$source_dir/${rel##*/}"
    done
fi
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
PYTHONPATH="$root" "$py" -Bs "$study/stage.py" "$source_dir" "$out/inputs"
PYTHONPATH="$root" "$py" -Bs "$study/reference.py" "$out/inputs" | cmp - "$study/reference.jsonl"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat __init__ table/__init__ table/operations table/grouped table/_horizontal; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
sha256sum "$out/wheels/"*.whl "$out/site/rastropy/"*.so
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
