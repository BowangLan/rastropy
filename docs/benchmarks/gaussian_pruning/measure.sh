#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/gaussian_pruning
out=$(realpath -m "$1")
mkdir "$out"
shift
(( $# > 0 ))
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
export PYTHONPATH="$root"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
old=$("$py" -BPs -c 'from docs.benchmarks.gaussian_pruning.study import BASELINE; print(BASELINE)')
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
git diff --name-only "$old" HEAD -- Cargo.toml Cargo.lock build.rs pyproject.toml uv.lock src/rastropy rust |
  cmp - <(printf '%s\n' rust/src/measure_blocks.rs rust/src/measure_blocks/functional.rs)
mkdir "$out/prior" "$out/data"
git archive "$old" Cargo.lock Cargo.toml LICENSE README.md build.rs pyproject.toml rust src |
  tar -xf - -C "$out/prior"
for sample in "$@"; do
    case "$sample" in
        quiet50|dip50) ;;
        *) "$py" -BPs -m docs.benchmarks.populations.archive "$out/data" "$sample" ;;
    esac
done
for engine in reverse adaptive; do
    src="$root"
    if [[ $engine == reverse ]]; then src="$out/prior"; fi
    dest="$out/$engine"
    (
        cd "$src"
        # A fresh target directory per implementation also prevents a
        # shared timestamp or incremental artifact from reusing the old solver.
        export CARGO_TARGET_DIR="$out/target-$engine"
        "$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$dest/wheels"
    )
    uv pip install --no-deps --python "$py" --target "$dest/site" --link-mode copy "$dest"/wheels/*.whl
    cmp "$dest/site/rastropy/"*.so <(unzip -p "$dest/wheels/"*.whl 'rastropy/*.so')
    while read -r path; do
        if [[ "$path" == src/*.py ]]; then
            cmp "$path" "$dest/site/${path#src/}"
        fi
    done < "$study/sources.txt"
done
for case in "$@"; do
    taskset -c "$cpu" "$py" -BPs "$study/run.py" "$out" "$case"
done
git diff --exit-code HEAD
