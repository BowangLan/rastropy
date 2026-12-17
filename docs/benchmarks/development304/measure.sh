#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development304
consumer=docs/benchmarks/development269/consumer
task=$1
out=$(realpath -m "$2")
unset PYTHONOPTIMIZE PYTHONPATH RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT PYO3_PYTHON
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export MPLCONFIGDIR="$out/mpl"
git diff --exit-code HEAD -- src rust build.rs Cargo.toml Cargo.lock uv.lock pyproject.toml "$study" "$consumer" examples/tess_footprints.py benchmarks/m17.py
mkdir -p "$out"
test ! -e "$out/site"
case "$task" in
    kepler) python3 -IS docs/benchmarks/development272/kepler_inputs.py ;;
    tiles|mosaic) ;;
    tess|raw|export)
        base=https://stpubdata.s3.amazonaws.com/tess/public/ffi/s0001/2018/206/4-3/
        manifest=docs/benchmarks/development302/inputs.sha256
        while read -r digest file; do
            if [[ ! -f "$out/$file" ]]; then
                curl -fsSL --retry 3 --proto '=https' --max-time 150 "$base$file" -o "$out/$file"
            fi
        done < "$manifest"
        (cd "$out" && sha256sum -c "$root/$manifest")
        ;;
    *) exit 2 ;;
esac
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
py="$out/tools/bin/python"
if [[ "$task" == mosaic || "$task" == tiles ]]; then
    UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$py"
    py="$out/consumer/bin/python"
    atlas=a4b82afb9b8337309500cc6892267709d8d50b4e
    if ! git cat-file -e "$atlas^{commit}" 2>/dev/null; then
        git fetch --no-tags --depth=1 https://github.com/BowangLan/rastropy.git "$atlas"
    fi
    mkdir -p "$out/inputs"
    for i in {0..7}; do
        git cat-file blob "$atlas:$i.fits.gz" > "$out/inputs/$i.fits.gz"
    done
    # prepare() rechecks sizes and SHA-256 against the original IRSA manifest.
    PYTHONPATH="$root" "$py" -Bs -m benchmarks.m17 "$out/inputs" --download
fi
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat __init__ _frame_copy wcs/__init__ wcs/_header wcs/_mapping wcs/_sample wcs/_grid; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
if [[ "$task" == mosaic ]]; then
    cpu=$("$py" -c 'import os; print(",".join(map(str,sorted(os.sched_getaffinity(0))[:4])))')
fi
export PYTHONPATH="$out/site:$root"
taskset -c "$cpu" "$py" -Bs "$study/keywords.py"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$task"
