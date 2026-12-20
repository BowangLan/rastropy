#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/bls_screen
revision=282d7c7ab518daa4b544e36a3b1893454c7a4a98
case "$2" in 0|1|2|3|4|smoke) ;; *) echo "unknown shard" >&2; exit 2;; esac
out=$(realpath -m "$1")
mkdir "$out" "$out/preview" "$out/current" "$out/original"
git diff --exit-code HEAD
git rev-parse HEAD
git archive "$revision" -- Cargo.toml Cargo.lock build.rs LICENSE README.md pyproject.toml uv.lock src/rastropy rust/src | tar -x -C "$out/original"
git ls-tree -r --name-only "$revision" rust/src src/rastropy | grep -E '\.(py|rs)$' | LC_ALL=C sort > "$out/preview.txt"
grep -vxF 'rust/src/bls/unit.rs' "$study/sources.txt" | cmp - "$out/preview.txt"
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
build_wheel() {
  local src=$1 dst=$2 sources=$3
  (
    cd "$src"
    export CARGO_TARGET_DIR="$dst/target"
    "$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$dst/wheels"
    uv pip install --no-deps --python "$py" --target "$dst/site" --link-mode copy "$dst"/wheels/*.whl
    cmp "$dst/site/rastropy/"*.so <(unzip -p "$dst/wheels/"*.whl 'rastropy/*.so')
    while read -r path; do
      if [[ "$path" == src/*.py ]]; then
        cmp "$path" "$dst/site/${path#src/}"
      fi
    done < "$sources"
  )
}
build_wheel "$out/original" "$out/preview" "$out/preview.txt"
build_wheel "$root" "$out/current" "$root/$study/sources.txt"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
taskset -c "$cpu" "$py" -BPs "$study/run.py" "$out" "$2"
git diff --exit-code HEAD
