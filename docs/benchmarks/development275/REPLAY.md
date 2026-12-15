# Reproduce the comparisons

## Check the published observations offline

With the locked main environment installed, run from the checkout root.

```bash
study=docs/benchmarks/development275
uv run --locked --no-sync python "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python "$study/verify_archive.py"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
```

The last command needs the specified solver in the uv cache or access to the
package index. The other checks need no network or research data. They inspect
the [audit and plan](plan.json), [worker records](notebook.json) and
[SDSS calls](sdss.json). The checker regenerates the balanced orders and
paired intervals, checks the recorded dispatch and state, and rejects
modified records. Checks of stored digests depend on the observers and
the integrity of the published records. To check the live computations
repeat the workloads.

## Repeat the workloads on Linux

The [measured source](https://github.com/BowangLan/rastropy/commit/f7048d938d78933bcafd3c399ddb8f373d08d61b)
contains the package and runners. Use Python 3.12.16, a Rust toolchain,
uv, Bash and an available logical CPU. Check the [domain](PROOF.md)
before running. A worker on an ineligible build can return correct answers
via delegation but will fail the benchmark's required dispatch checks.
The notebook run takes several hours on the measurement host. Start with
an empty output directory and run these blocks in the same shell.

```bash
set -euo pipefail
study=docs/benchmarks/development275
consumer="$study/consumer"
out=$(mktemp -d)
cpu=1
uv sync --locked --python 3.12.16
uv sync --locked --project "$consumer" --python 3.12.16
uv run --locked --no-sync maturin build --release --locked \
  --interpreter "$PWD/.venv/bin/python" --out "$out/wheels"
uv --no-cache pip install --no-deps --reinstall --link-mode=copy \
  --target "$out/install" "$out"/wheels/*.whl
cmp "$out/install/rastropy/"*.so <(unzip -p "$out"/wheels/*.whl 'rastropy/*.so')
uv run --locked --no-sync python -B - "$out/install" <<'PY'
import sys
from pathlib import Path
root = Path(sys.argv[1])
for file in Path("src/rastropy").rglob("*.py"):
    if file.read_bytes() != (root / file.relative_to("src")).read_bytes():
        raise RuntimeError(file)
PY
url=https://raw.githubusercontent.com/lenstronomy/lenstronomy-tutorials/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9
curl -fLsS "$url/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb" -o "$out/lens.ipynb"
curl -fLsS https://das.sdss.org/va/qsocat/dr7qso.dat.gz -o "$out/catalog.gz"
echo "5261c41a7ebe1ccf50865a741bf3daeb326c32fdd09a67132a3c5c5cf109ab6c  $out/lens.ipynb" | sha256sum -c -
echo "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db  $out/catalog.gz" | sha256sum -c -
```

Fix the numerical thread pools, plotting backend, seeds and affinity.
The two extra audit workers may run on different CPUs. The published
audits used CPUs 1 and 2 and the measured workers used CPU 1. Only
the candidate workers see the release wheel. The shared SDSS process
imports both implementations before the warmups.

```bash
unset PYTHONPATH RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 MPLBACKEND=Agg TZ=UTC SOURCE_DATE_EPOCH=1483228800
runner=(taskset -c "$cpu" uv run --offline --no-sync --locked --project "$consumer" python -B)
PYTHONPATH="$PWD" "${runner[@]}" "$consumer/chain.py" "$out/lens.ipynb" \
  "$out/reference.json" stock --audit >"$out/reference.log" 2>&1
PYTHONPATH="$PWD:$out/install" "${runner[@]}" "$consumer/chain.py" "$out/lens.ipynb" \
  "$out/grid-audit.json" grid --audit >"$out/grid-audit.log" 2>&1
PYTHONPATH="$out/install:$PWD" taskset -c "$cpu" uv run --offline --locked --no-sync \
  python -B "$study/sightlines.py" "$out/catalog.gz" "$out/sdss.json"
"${runner[@]}" "$study/measure.py" "$out/lens.ipynb" "$out/install" \
  "$out/reference.json" "$out/grid-audit.json" "$out/jobs"
cp "$out/jobs/plan.json" "$out/plan.json"
uv run --locked --no-sync python -B "$study/report.py" \
  --directory "$out" --collect "$out/jobs" | tee "$out/REPORT.md"
```

The [driver](measure.py) checks output agreement on every completed
worker. If validation fails, keep the directory to diagnose the first
failure. The fixed trial count, version checks and observed model count
apply to this notebook, seed and locked profile. Changes in libraries or
inputs can require a separate experiment. To use the later reporting
scripts with the measured commit, supply them from the same published
study directory alongside the original drivers.
