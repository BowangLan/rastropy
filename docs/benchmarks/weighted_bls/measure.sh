#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/weighted_bls
reference=5706ec9e4e8d7a92a0aa374beca22709f4fe7e44
out=$(realpath -m "$1")
objective=$2
shard=$3
mode=${4:-full}
case "$objective:$shard" in likelihood:[0-4]|snr:[0-4]) ;; *) echo "unknown shard" >&2; exit 2;; esac
case "$mode" in full|practice) ;; *) echo "unknown mode" >&2; exit 2;; esac
mkdir "$out" "$out/current"
git diff --exit-code HEAD
git rev-parse HEAD
git ls-files 'rust/src/*.rs' 'src/rastropy/*.py' | LC_ALL=C sort | cmp - "$study/sources.txt"
mkdir "$out/preview" "$out/original"
git archive "$reference" -- Cargo.toml Cargo.lock build.rs LICENSE README.md pyproject.toml uv.lock src/rastropy rust/src | tar -x -C "$out/original"
git ls-tree -r --name-only "$reference" rust/src src/rastropy | grep -E '\.(py|rs)$' | LC_ALL=C sort | cmp - <(grep -Fvx 'rust/src/bls/unit/weighted.rs' "$study/sources.txt")
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --python 3.12.16 --no-install-project
py="$out/tools/bin/python"
build_wheel() {
  local src=$1 dst=$2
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
    done < "$root/$study/sources.txt"
  )
}
build_wheel "$out/original" "$out/preview"
build_wheel "$root" "$out/current"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
export PYTHONPATH="$root"
taskset -c "$cpu" "$py" -BPs "$study/run.py" "$out" "$objective" "$shard" "$mode"
git diff --exit-code HEAD
