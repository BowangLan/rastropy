#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development302
consumer=docs/benchmarks/development266/consumer
task=$1
out=$(realpath -m "$2")
unset PYTHONOPTIMIZE PYTHONPATH RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT PYO3_PYTHON
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD -- src rust build.rs Cargo.toml Cargo.lock uv.lock pyproject.toml "$study" "$consumer" examples/tess_centroids.py
mkdir -p "$out"
test ! -e "$out/site"
case "$task" in
    medium|large|super|exposure|astropy|photutils) count=1 ;;
    series) count=10 ;;
    *) exit 2 ;;
esac
base=https://stpubdata.s3.amazonaws.com/tess/public/ffi/s0001/2018/206/4-3/
head -n "$count" "$study/inputs.sha256" > "$out/inputs.sha256"
while read -r digest file; do
    if [[ ! -f "$out/$file" ]]; then
        curl -fsSL --retry 3 --proto '=https' --max-time 150 "$base$file" -o "$out/$file"
    fi
done < "$out/inputs.sha256"
(cd "$out" && sha256sum -c inputs.sha256)
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$out/tools/bin/python"
py="$out/consumer/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat __init__ nddata/__init__ nddata/utils nddata/_centroid; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$out/site:$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$task"
