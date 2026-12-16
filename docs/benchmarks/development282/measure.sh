#!/usr/bin/env bash
# Run from a clean full checkout with the previous revision available.
set -euo pipefail
task=$1
out=$(realpath -m "$2")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development282
consumer=docs/benchmarks/development271/consumer
old=8b875b1b4a591a10d33ee759b6365ff19088027d
mkdir -p "$out"/{source,mpl}
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export PYTHONHASHSEED=0 TZ=UTC SOURCE_DATE_EPOCH=1483228800 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
py="$consumer/.venv/bin/python"
case "$task" in
  original|adapted)
    file=astroplan-scheduling.rst
    url=https://raw.githubusercontent.com/astropy/astroplan/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst
    digest=cb9573c9197011f12212f06d968993abc6c6a24c2e9ca9f366d533bae5384c2a ;;
  medium|large|super)
    file=dr25.csv
    url=$("$py" -B -c "from examples.kepler_windows import URL;print(URL)")
    digest=$("$py" -B -c "from examples.kepler_windows import SHA256;print(SHA256)") ;;
  *) exit 2 ;;
esac
if [[ ! -f "$out/$file" ]]; then
  curl --proto '=https' -fsSL --retry 3 --max-time 300 "$url" -o "$out/$file"
fi
echo "$digest  $out/$file" | sha256sum -c -
git archive "$old" | tar -xf - -C "$out/source"
for arm in previous current; do
    source_dir="$root"
    if [[ $arm == previous ]]; then source_dir="$out/source"; fi
    (cd "$source_dir"; "$root/.venv/bin/maturin" build --locked --release \
        --interpreter "$root/.venv/bin/python" --out "$out/wheels-$arm")
    uv pip install --no-deps --target "$out/$arm" --link-mode copy "$out/wheels-$arm/"*.whl
    cmp "$out/$arm/rastropy/"*.so <(unzip -p "$out/wheels-$arm/"*.whl 'rastropy/*.so')
    cmp "$out/$arm/rastropy/time/_scales.py" "$source_dir/src/rastropy/time/_scales.py"
done
export PYTHONPATH="$root:$root/docs/benchmarks/development277"
"$py" -sB -c 'import matplotlib.pyplot'
exec taskset -c "$cpu" "$py" -sB "$study/measure.py" "$task" "$out"
