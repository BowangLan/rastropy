#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development378
out=$(realpath -m "$1")
mkdir "$out"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
export PYTHONPATH="$root"
if [[ -n "${COMMON_INPUTS:-}" ]]; then
    ln -s "$(realpath -e "$COMMON_INPUTS")" "$out/inputs"
else
    "$py" -Bs - "$out/inputs" <<'PY'
import sys
from pathlib import Path
from docs.benchmarks.development373.inputs import download
for group in ("m13","jwst","tess"):
    download(Path(sys.argv[1]), group)
PY
    "$py" -IS docs/benchmarks/development357/download.py dr12/boss/qso/DR12Q/Superset_DR12Q.fits 115951680 "$out/inputs"
fi
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
"$py" -Bs "$study/selection.py"
taskset -c "$cpu" "$py" -Bs "$study/observed.py" "$out/inputs" > "$out/observed.jsonl"
taskset -c "$cpu" "$py" -Bs "$study/negative.py" "$out"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
while read -r path; do
    if [[ "$path" == src/*.py ]]; then
        cmp "$path" "$out/site/${path#src/}"
    fi
done < "$study/sources.txt"
for tier in open read getdata table header sky getval wcs info scalar unit collect; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
taskset -c "$cpu" "$py" -Bs "$study/observed.py" "$out/inputs" > "$out/after.jsonl"
cmp "$out/observed.jsonl" "$out/after.jsonl"
git diff --exit-code HEAD
