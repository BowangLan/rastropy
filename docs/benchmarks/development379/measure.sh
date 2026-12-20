#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development379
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
if [[ -n "${SCALARS_INPUTS:-}" ]]; then
    ln -s "$(realpath -e "$SCALARS_INPUTS")" "$out/inputs"
else
    mkdir "$out/inputs"
    "$py" -IS docs/benchmarks/development357/download.py dr12/boss/qso/DR12Q/Superset_DR12Q.fits 115951680 "$out/inputs"
fi
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
taskset -c "$cpu" "$py" -Bs "$study/observed.py" "$out/inputs" > "$out/observed.jsonl"
cmp "$study/observed.jsonl" "$out/observed.jsonl"
taskset -c "$cpu" "$py" -Bs "$study/negative.py" "$out"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
while read -r path; do
    if [[ "$path" == src/*.py ]]; then
        cmp "$path" "$out/site/${path#src/}"
    fi
done < "$study/sources.txt"
for tier in scalar degrees angles epochs redshifts tiny public catalog collect packed array flags column; do
    taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$tier"
done
taskset -c "$cpu" "$py" -Bs "$study/observed.py" "$out/inputs" > "$out/after.jsonl"
cmp "$out/observed.jsonl" "$out/after.jsonl"
git diff --exit-code HEAD
