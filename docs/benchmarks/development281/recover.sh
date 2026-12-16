#!/usr/bin/env bash
# Unscored runs. Never modify the original measurement jobs or their inputs.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development281
profile=docs/benchmarks/development275/consumer
out=$(realpath -m "$1")
mkdir -p "$out"
unset PYTHONPATH PYO3_PYTHON PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION UV_PROJECT_ENVIRONMENT
unset NPY_DISABLE_CPU_FEATURES
export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800 TZ=UTC PYTHONHASHSEED=0 MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
uv sync --locked --python 3.12.16 --no-install-project
uv sync --locked --project "$profile" --python "$root/.venv/bin/python"
.venv/bin/maturin build --locked --release --interpreter "$root/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --target "$out/site" --link-mode copy "$out/wheels/"*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
url=https://raw.githubusercontent.com/lenstronomy/lenstronomy-tutorials/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9
url="$url/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb"
curl --proto '=https' -fLsS --retry 3 --max-time 600 "$url" -o "$out/lens.ipynb"
py="$profile/.venv/bin/python"
cmd=(taskset -c "$cpu" "$py" -sB "$study/recover.py" "$out")
export PYTHONPATH="$root"
"${cmd[@]}" stock stock
export PYTHONPATH="$out/site:$root"
"${cmd[@]}" current current
python3 -IS - "$out" <<'PY'
import json,sys
from pathlib import Path
stock,current=(json.loads((Path(sys.argv[1])/f"{arm}.json").read_bytes()) for arm in ("stock","current"))
for key in ("array","measurement","trace","features","host","versions","notebook"):
    if stock[key]!=current[key]:
        raise ValueError(f"same-host difference in {key}")
PY
# Limit NumPy to the common v3 dispatch level in a fresh process. Record
# actual active dispatch targets, since a CPU can already have that limit.
disabled=$("$py" -B -c 'import numpy as n
c=n._core._multiarray_umath
print(",".join(k for k in c.__cpu_dispatch__ if c.__cpu_features__[k] and k in ("X86_V4","AVX512_ICL","AVX512_SPR")))')
if [[ -n "$disabled" ]]; then
  NPY_DISABLE_CPU_FEATURES="$disabled" "${cmd[@]}" current limited
fi
