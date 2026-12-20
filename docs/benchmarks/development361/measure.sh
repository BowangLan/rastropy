#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development361
task=$1
case "$task" in
    medium|large|super) ;;
    *) exit 2 ;;
esac
out=$(realpath -m "$2")
mkdir "$out"
mkdir "$out/inputs"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
name=ztf-dr24-npix558.parquet
if [[ -n "${ZTF_CATALOG:-}" ]]; then
    cp "$ZTF_CATALOG" "$out/inputs/$name"
else
    url=https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats
    curl -fsSL --proto '=https' --retry 3 --max-time 600 -o "$out/inputs/$name" \
        "$url/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet"
fi
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $out/inputs/$name" | sha256sum -c -
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --extra benchmark-data --no-install-project
py="$out/tools/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat __init__ __main__ _quantity_scope _angle_scope _coordinate_text \
         coordinates/__init__ coordinates/_batch coordinates/_angle_lists; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
sha256sum "$out/wheels/"*.whl "$out/site/rastropy/"*.so
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$task"
