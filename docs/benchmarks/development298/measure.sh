#!/usr/bin/env bash
set -euo pipefail
task=$1
out=$(realpath -m "$2")
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development298
profile=docs/benchmarks/development275/consumer
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800 TZ=UTC PYTHONHASHSEED=0 MPLBACKEND=Agg
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
export LENS_CPUS=$(python3 -c 'import os; print(",".join(map(str, sorted(os.sched_getaffinity(0))[:4])))')
mkdir -p "$out"
git diff --exit-code HEAD -- rust src examples "$study" "$profile" Cargo.toml Cargo.lock build.rs uv.lock pyproject.toml
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$profile" --python "$root/.venv/bin/python"
read -r url name expected < <(PYTHONPATH="$root" .venv/bin/python -B "docs/benchmarks/development297/study.py" "$task")
if [[ ! -f "$out/$name" ]]; then
    curl --proto '=https' -fLsS --retry 3 --max-time 600 "$url" -o "$out/$name"
fi
echo "$expected  $out/$name" | sha256sum --check
.venv/bin/maturin build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
base=$(PYTHONPATH="$root:$root/$study" .venv/bin/python -B -c 'from protocol import BEFORE;print(BEFORE)')
if ! git cat-file -e "$base^{commit}" 2>/dev/null; then
    git fetch --no-tags --depth 1 origin "$base"
fi
mkdir "$out/before-src"
git archive "$base" -- Cargo.lock Cargo.toml build.rs src rust README.md LICENSE pyproject.toml uv.lock |
    tar -x -C "$out/before-src"
(
    cd "$out/before-src"
    "$root/.venv/bin/maturin" build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/before-wheels"
)
uv pip install --no-deps --target "$out/before-site" --link-mode copy "$out/before-wheels/"*.whl
cmp "$out/before-site/rastropy/"*.so <(unzip -p "$out/before-wheels/"*.whl 'rastropy/*.so')
export MPLCONFIGDIR="$out/mpl" PYTHONPATH="$root"
exec taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/driver.py" "$task" "$out"
