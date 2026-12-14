# Verify or repeat the Parquet measurements

Run Bash from the project root or from the extracted study archive.
The benchmark used Linux x86-64, glibc ≥ 2.38, CPython 3.12.16, Astropy
7.2.4, NumPy 2.5.5, pandas 3.1.2 and PyArrow 23.0.0. The Rust wheel
is specific to CPython 3.12 and this platform. Its setup uses CPU 2,
and the project tests also use CPUs 0 and 1. Keep Python assertions
enabled. CPU affinity and package versions are part of the recorded
benchmark identity. A different setup needs a separate measurement.

## Check the supplied results

This does not require the survey file. The initial uv synchronization
may need network access. Use a fresh environment to avoid changing an
existing checkout. The workflow below installs the supplied wheel.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development249"
work=$(mktemp -d)
export UV_PROJECT_ENVIRONMENT="$work/venv"
unset PYTHONPATH RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra parquet --no-install-project
uv pip install --python "$work/venv/bin/python" --offline --no-deps "$O"/*.whl
uv pip check --python "$work/venv/bin/python"
py=(uv run --locked --offline --no-sync python -B)
"${py[@]}" "$O/verify.py" > "$work/audit.json"
cmp "$work/audit.json" "$O/AUDIT.json"
"${py[@]}" "$O/verify.py" --survey
"${py[@]}" -m pytest -q -p no:cacheprovider "$O/test_verify.py" \
  tests/test_table_parquet*.py tests/test_table_lightcurve.py tests/test_native_buffers.py
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
python -BS "$O/recurrence.py" > "$work/recurrence.json"
cmp "$work/recurrence.json" "$O/raw/recurrence.json"
```

The chart test uses Node to exercise all six views with an in-memory
DOM. [The verifier](verify.py) checks the package payloads, original
reference and dispatch journals, trial order, state observations, input
and output digests, test counts and timing statistics. Its code before
the timing plan was sealed is saved as [text](raw/before-measure.py.txt).
Checksums establish consistency with the recorded artifacts. They
cannot independently attest to the execution host or prove correctness.

## Run the six comparisons afresh

Retrieve the public [IRSA survey input](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
or reuse a local copy with the same SHA-256. The 247 MB file is separate
from the distribution. The three derived catalogs must regenerate with
the same byte hashes. The host used about 8 GB of RAM in total capacity.
Allow about an hour or more without competing builds or tests.

```bash
path="$work/part0.snappy.parquet"
curl --fail --location --proto '=https' \
  'https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet' \
  -o "$path"
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $path" | sha256sum -c
bash "$O/replay.sh" "$path" "$work/new-run"
```

[The launcher](replay.sh) creates a new directory, reinstalls the wheel
in isolation, rebuilds the fixtures and runs independent reference,
admission and measurement workers. The verifier requires the scientific
outputs and state observations to match. Times and intervals vary.
See `new-run/METRICS.md`, `new-run/timings.html` and `new-run/AUDIT.json`.

## Repeat the five-file parity check

This can run independently of the timed jobs. Keep the environment
from the first section. [The downloader](inputs.py) uses the archived
[DR24 partition index](raw/partition_info.csv) and [MD5 list](raw/md5sums.txt).
It verifies existing files and downloads missing files to a temporary
path before placing them in the data directory. Allow 1.67 GB for the
five Parquet files and time for the stock Astropy clipping loop. If you
already fetched pixel 558 above, reuse it at
`$work/data/ztf-dr24-npix558.parquet`.

```bash
mkdir "$work/survey"
uv pip install --offline --no-deps --target "$work/survey/install" "$O"/*.whl
"${py[@]}" "$O/inputs.py" "$work/data" > "$work/shards.json"
cmp "$work/shards.json" "$O/raw/shards.json"
"${py[@]}" "$O/leaves.py" "$work/data" > "$work/leaves.json"
cmp "$work/leaves.json" "$O/raw/leaves.json"
bash "$O/survey.sh" "$work/data" > "$work/survey/survey-stock.jsonl"
bash "$O/survey.sh" "$work/data" "$work/survey/install" > "$work/survey/survey-wheel.jsonl"
"${py[@]}" "$O/verify.py" --survey --replay "$work/survey" > "$work/survey/check.json"
for mode in stock wheel; do
  cmp "$work/survey/survey-$mode.jsonl" "$O/raw/survey-$mode.jsonl"
done
```

The numerical reference and wheel workers run in separate processes.
Both must finish. Their stderr logs report progress. The verifier checks
the worker, recipe and native binary hashes, the file set and order,
the independently regenerated column data, every recorded science
digest and size, and the original unbatched result for pixel 558.

## Optional checks

```bash
install="$work/new-run/install"
PYTHONPATH="$install" "${py[@]}" "$O/stress.py" "$path" "$install" > "$work/stress.json"
uv run --locked --no-sync --with z3-solver==4.15.4.0 \
  python -B "$O/proof.py" > "$work/proof.json"
for f in stress proof; do cmp "$work/$f.json" "$O/raw/$f.json"; done
bash "$O/memory.sh" "$path" "$work/new-run/vectors" "$install" "$work/rss.jsonl"
mkdir "$work/tests"
uv pip install --no-deps --offline --target "$work/tests/wheel-install" "$O"/*.whl
bash "$O/focus.sh" "$work/tests"
bash "$O/upstream.sh" "$work/tests" base local
```

For the alternative pandas run, prepopulate the uv cache with
`uv run --locked --no-sync --with pandas==2.3.3 python -c 'import pandas'`
and pass `base-v2 local-v2` to [upstream.sh](upstream.sh). The wrapper
records the known failing test on the locked version in its XML. Inspect
the actual results even when the launcher exits successfully.

[The full suite](complete.sh) also used an auxiliary Lightkurve install
and Kepler data at the host paths in that script. [CCDProc](consumer.sh)
ran in its own environment. Those extra environments are unnecessary
for the Parquet tasks. The [public code sample](../development229/SURVEY.md)
defines the sources and the limits of the call inventory.

## Build identities

[Source](source.json) and [tests](tests.json) have separate manifests
and byte archives. [The build](dist.sh) and [independent sdist rebuild](rebuild.sh)
used the locked Cargo cache and an in-place project environment. Use a
fresh checkout to repeat historical builds. The comparison covers every
file under `rastropy/` in both wheels. ZIP timestamps and metadata can
vary. [Qualification](qualify.sh) and [pin insertion](pin.py) operated on
the version before adding the native digest to the binary-specific MAD
allowlist. The supplied sources already contain it. A different build may
use reference fallbacks.
