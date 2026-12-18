#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
tier=$1
out=$(realpath -m "$2")
case "$tier" in medium|large|super) ;; *) exit 2 ;; esac
mkdir "$out"
unset PYTHONPATH PYTHONOPTIMIZE PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export MPLCONFIGDIR="$out/mpl" UV_PROJECT_ENVIRONMENT="$out/venv"
study=docs/benchmarks/development312
git diff --exit-code HEAD
if [[ -n "${SOLAR_OVERRIDE:-}" ]]; then
    cp "$SOLAR_OVERRIDE" "$out/solar"
else
    curl --proto '=https' -fsSL --max-time 480 --retry 2 \
      https://www.astro.physik.uni-goettingen.de/research/flux_atlas/solar_atlas_V1_405-1065 -o "$out/solar"
fi
uv sync --locked --python 3.12.16 --no-install-project
py="$out/venv/bin/python"
"$out/venv/bin/maturin" build --locked --release --interpreter "$py" --out "$out/wheel"
uv pip install --python "$py" --target "$out/install" --no-deps --link-mode copy "$out/wheel/"*.whl
cmp "$out/install/rastropy/"*.so <(unzip -p "$out/wheel/"*.whl 'rastropy/*.so')
for mod in _gaussian _gaussian_line _config _table_scope __init__
do
    cmp "src/rastropy/$mod.py" "$out/install/rastropy/$mod.py"
done
export PYTHONPATH="$root"
"$py" -Bs "$study/work.py" "$out/solar" "$out/solar.npy"
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
