#!/usr/bin/env bash
# From the repository root, use a fresh directory for each independent slot.
set -euo pipefail
slot=$1
work=$(realpath -m "$2")
case "$slot" in [0-7]) ;; *) echo "Use a slot from 0 through 7" >&2; exit 1 ;; esac
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development343
base=1211660ae5a9b72c2dfe53b56945ca916f97b6ab
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$work"
test ! -e "$work/base"
git diff --exit-code HEAD -- rust src docs/benchmarks/development342 "$study" Cargo.toml Cargo.lock pyproject.toml uv.lock build.rs
if [ -z "${ZTF_CATALOG:-}" ]; then
  ZTF_CATALOG="$work/ztf.parquet"
  url='https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet'
  curl -fsSL --proto '=https' --retry 3 "$url" -o "$ZTF_CATALOG"
fi
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $ZTF_CATALOG" | sha256sum -c
uv sync --locked --extra benchmark-data --python 3.12.16 --no-install-project
mkdir "$work/base"
git archive "$base" -- rust src Cargo.toml Cargo.lock pyproject.toml README.md LICENSE build.rs | tar xf - -C "$work/base"
for f in Cargo.toml Cargo.lock;do cmp "$work/base/$f" "$f";done
(
  cd "$work/base"
  "$root/.venv/bin/maturin" build --locked --release --interpreter "$root/.venv/bin/python" --out "$work/wheels"
)
uv pip install --no-deps --link-mode copy --target "$work/old" "$work/wheels/"*.whl
for f in _quantity_scope.py _config.py;do cmp "$work/base/src/rastropy/$f" "$work/old/rastropy/$f";done
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$root/src:$root"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
exec taskset -c "$cpu" .venv/bin/python -sB "$study/measure.py" "$ZTF_CATALOG" "$work/old" "$work/data.json" "$slot"
