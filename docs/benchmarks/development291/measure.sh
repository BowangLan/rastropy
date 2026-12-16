#!/usr/bin/env bash
# One fresh, disposable output directory per M17 tier.
set -euo pipefail
tier=$1
out=$(realpath -m "$2")
case "$tier" in medium|large|super) ;; *) echo "Expected medium, large or super" >&2; exit 1 ;; esac
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development291
consumer=docs/benchmarks/development269/consumer
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
mkdir -p "$out"
test ! -e "$out/raw"
git diff --exit-code HEAD -- rust src "$study" "$consumer" benchmarks/m17.py Cargo.toml Cargo.lock pyproject.toml uv.lock build.rs
cpus=$(python3 -c 'import os; cpus=sorted(os.sched_getaffinity(0))[:4]; assert len(cpus)>=2;print(",".join(map(str,cpus)))')
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --link-mode copy --target "$out/site" "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
export PYTHONPATH="$root" MPLCONFIGDIR="$out/mpl"
inputs=${M17_INPUTS:-"$out/inputs"}
python="$consumer/.venv/bin/python"
"$python" -sB -m benchmarks.m17 "$inputs" --download
exec taskset -c "$cpus" "$python" -sB "$study/run.py" "$out" "$inputs" "$tier"
