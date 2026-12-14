# Replaying the ZTF photometry study

Use Bash in the repository root, with assertions enabled. The recorded
environment used Linux x86-64, CPython 3.12.16, uv 0.13.13 and Rust
1.100.1. The saved CPython 3.12 wheel requires glibc 2.38 or newer.
Builds with different native digests require separate qualification.

## Audit without running the benchmarks

The saved data include an 18 MiB compressed array archive. The audit uses
the project’s locked Python dependencies. The optional chart test uses Node.

```bash
O=docs/benchmarks/development230
(cd "$O" && sha256sum -c SHA256SUMS)
uv run --locked --offline --no-sync python -B "$O/verify.py"
uv run --locked --offline --no-sync python -B -m pytest -p no:cacheprovider -q "$O/test_verify.py"
python -B -S "$O/check_chart.py"
```

For a new checkout, first run `uv sync --locked --python 3.12.16 --extra benchmark-data`.
The hashes depend on the saved manifest being trusted. The audit reads
saved observations without loading either writer. To regenerate the
table and chart from the checked audit, run `python -B -S "$O/metrics.py"`.

## Repeat the paired runs

Use a fresh scratch directory and at least two available CPUs numbered
1 and 2. Allow several GiB of available memory for concurrent workers and
filesystem caching. Each worker took many minutes. Use the archived
version of [the main driver](../../../benchmarks/ecsv.py) if the working
tree has moved on. Run all commands in one Bash session.

```bash
set -euo pipefail
O=docs/benchmarks/development230
run=$(mktemp -d)
uv pip install --no-deps --offline --target "$run/wheel-install" "$O"/*.whl
uv run --locked --offline --no-sync python -B - "$O" "$run" <<'PY'
import sys
from pathlib import Path
import numpy as np
study, work = map(Path, sys.argv[1:])
out = work / "input"
out.mkdir()
with np.load(study / "raw/visits.npz", allow_pickle=False) as data:
    for name in ("objectid", "filterid", "mag", "magerr", "mask"):
        np.save(out / (name + ".npy"), data[name], allow_pickle=False)
PY
unset RASTROPY_DISABLE_ACCELERATION
bash "$O/measure.sh" 0 "$run" &
job0=$!
bash "$O/measure.sh" 1 "$run" &
job1=$!
wait "$job0"
wait "$job1"
bash "$O/roundtrip.sh" "$run"
bash "$O/data_mask.sh" "$run"
uv run --locked --offline --no-sync python -B "$O/verify.py" --measurements "$run"
```

The recorded two workers began roughly 69 seconds apart, with other
work on CPU 0. For the saved measurements each follow-up began when
its own CPU became available. The commands above wait for both primary
workers before the follow-ups. The verifier deliberately checks runtime
versions, hardware affinity, script digests, compiled code and timing
order. Timings themselves will vary. Each output journal is created
exclusively. Use a fresh directory for another study.

## Regenerate from the public light curves

The masked arrays are an extract of [ZTF DR24 at IRSA](https://irsa.ipac.caltech.edu/cloud_access/index.html).
The parent file is 247,489,315 bytes. This optional step downloads that
file. The loader verifies the complete SHA-256 before decoding. The
benchmark-data extra includes PyArrow 23.0.0.

```bash
O=docs/benchmarks/development230
work=$(mktemp -d)
url=$(uv run --locked --no-sync python -B -c 'from benchmarks.ztf import PINNED_REFERENCE as p; print(p["url"])')
curl --fail --location --proto '=https' "$url" --output "$work/ztf.parquet"
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$O/input.py" "$work/ztf.parquet" "$work/input"
cmp "$work/input/input.json" "$O/input.json"
uv run --locked --no-sync python -B "$O/catalog.py" "$work/input" > "$work/reference.jsonl"
mkdir "$work/modern"
cp "$O/astropy803.toml.txt" "$work/modern/pyproject.toml"
cp "$O/astropy803.lock.txt" "$work/modern/uv.lock"
env -u PYTHONPATH uv run --locked --python 3.12.16 --project "$work/modern" python -B "$PWD/$O/catalog.py" "$work/input" > "$work/modern.jsonl"
python -B -S - "$O/oracle.jsonl" "$work/reference.jsonl" "$work/modern.jsonl" <<'PY'
import json, sys
def results(path):
    with open(path) as f:
        return [(r["case"], r["n"], r["mask"], r["output"]) for r in map(json.loads, f)]
a, b, c = map(results, sys.argv[1:])
assert a == b == c
PY
```

## Test and build history

For a local wheel check after the paired setup, use the scratch
installation. This prevents a development module from shadowing the wheel.

```bash
export PYTHONPATH="$run/wheel-install:$PWD"
uv run --locked --offline --no-sync python -B -m pytest -q tests/test_ecsv.py tests/test_native_buffers.py
uv run --locked --offline --no-sync python -B "$O/float_stress.py" > "$run/float.log"
uv run --locked --offline --no-sync python -B "$O/exhaust.py" > "$run/exhaust.log"
cmp "$O/raw/float.log" "$run/float.log"
cmp "$O/raw/exhaust.log" "$run/exhaust.log"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked --offline --lib
```

[Full suite](complete.sh), [upstream ECSV](upstream.sh), [package](dist.sh)
and [rebuild](rebuild.sh) scripts record the local paths and build steps.
They assume the original scratch paths, auxiliary Lightkurve dependencies
and Kepler fixture. The original binary allowlist update used [a staged
copy](qualify.sh) before [updating the pin](pin.py). The archived source
already includes the update. Use fresh scratch paths for rebuilding.
The archive includes [136 code and build inputs](sources.tar.gz) and
[170 test files](tests.tar.gz). The main timing driver is included with
the code archive.

To repeat the source-incidence check, obtain the ten pinned archives
with the [previous survey](../development229/REPRODUCE.md#source-survey-and-validation-history).
Run `uv run --locked --no-sync python -B -S "$O/incidence.py" "$work/src"`
with the location of those source archives. This parses the package
files as data and checks them against that survey's digests.
