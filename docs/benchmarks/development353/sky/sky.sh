#!/usr/bin/env bash
set -euo pipefail
tier=$1
out=$(realpath -m "$2")
case "$tier" in medium|large|super) ;; *) exit 2 ;; esac
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development353/sky
consumer=docs/benchmarks/development269/consumer
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir "$out"
git diff --exit-code HEAD
git diff --exit-code 5de84dd602294f40c19f33278c3dc3c340026ea1 HEAD -- rust src Cargo.toml Cargo.lock pyproject.toml uv.lock build.rs
if [ -z "${ZTF_CATALOG:-}" ]; then
  ZTF_CATALOG="$out/ztf.parquet"
  url='https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet'
  curl -fsSL --proto '=https' --retry 3 --max-time 180 "$url" -o "$ZTF_CATALOG"
fi
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $ZTF_CATALOG" | sha256sum -c
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
py="$out/tools/bin/python"
export UV_PROJECT_ENVIRONMENT="$out/consumer"
uv sync --locked --project "$consumer" --python "$py"
"$out/tools/bin/maturin" build --locked --release --interpreter "$py" --out "$out/wheels"
uv --no-cache pip install --no-deps --python "$py" --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for name in _plot_legends _config __init__;do cmp "src/rastropy/$name.py" "$out/site/rastropy/$name.py";done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root" MPLCONFIGDIR="$out/mpl"
exec taskset -c "$cpu" uv run --locked --no-sync --project "$consumer" --with pyarrow==23.0.0 python -Bs "$study/collect.py" "$out" "$tier" "$ZTF_CATALOG"
