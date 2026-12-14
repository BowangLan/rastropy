# Reproduce catalog and spectrum results

Run from the repository root with Bash and assertions enabled. The
saved wheel targets Linux x86-64, glibc 2.38 or later and CPython 3.12.
This run used Python 3.12.16, uv 0.13.13 and Rust 1.100.1. To populate
the project environment on a fresh checkout, start with
`uv sync --locked --python 3.12.16 --extra benchmark-data`.

## One-command replay

With the project and consumer dependencies cached by uv, this command
performs the offline setup, runs the two primary workers followed by the
control engines and spectra, and checks the new measurements. It needs
CPUs 0, 1 and 2 and a new destination. Keep the resulting journals and
`estimates.json` together. Timing takes many minutes.

```bash
uv run --locked --offline --no-sync python -B docs/benchmarks/development231/replay.py ./ztf-replay
```

Append `--prepare-only` to check the build, inputs and consumer examples
without launching benchmarks. Use a different destination for the next run.
For an empty consumer cache, use the separate project sync in the manual
procedure below once with network access. The [launcher](replay.py)
uses the recorded shell drivers. The [preparation check](raw/quick.log)
ran on fresh files. Its [coordination tests](test_replay.py) simulate
worker success and failure, checking the successful path against saved
journals. The reported timings came from launching the drivers directly.

## Audit the saved evidence

The audit restores data from the previous study, recomputes expected
column bytes, checks package contents, validates the journals and
recalculates the reported intervals. It requires NumPy and the Python
standard library. It does not import either implementation. Trust in the
recorded hashes and the measurement host is assumed.

```bash
O=docs/benchmarks/development231
(cd "$O" && sha256sum -c SHA256SUMS)
uv run --locked --offline --no-sync python -B "$O/verify.py"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py" "$O/test_replay.py"
python -B -S "$O/metrics.py"
python -B -S "$O/check_chart.py"
```

The final command uses Node to exercise every chart selection. The
[source archive](sources.tar.gz) contains 139 inputs including both
benchmark drivers. The [test archive](tests.tar.gz) contains 171 project
test files. If the working tree changes, use the recorded versions of
the drivers in a scratch checkout, retaining both studies under `docs`.

## Prepare a clean run

Use a new directory for each replay. These commands install the saved
wheel without rebuilding it, recover all five arrays, regenerate each
ECSV file and verify its byte count and SHA-256. To download and verify
the original Parquet data instead, follow the [public source procedure](../development230/REPRODUCE.md#regenerate-from-the-public-light-curves).

```bash
set -euo pipefail
O=docs/benchmarks/development231
run=$(mktemp -d)
unset RASTROPY_DISABLE_ACCELERATION
uv pip install --no-deps --offline --target "$run/wheel-install" "$O"/*.whl
export PYTHONPATH="$run/wheel-install:$PWD"
uv run --locked --offline --no-sync python -B - "$O" "$run" <<'PY'
import sys
from pathlib import Path
import numpy as np
study, work = map(Path, sys.argv[1:])
sys.path.insert(0, str(study.resolve()))
from profile_reads import prepare
folder = work / "input"
folder.mkdir()
with np.load(study.parent / "development230/raw/visits.npz", allow_pickle=False) as z:
    for name in ("objectid", "filterid", "mag", "magerr", "mask"):
        np.save(folder / (name + ".npy"), z[name], allow_pickle=False)
(work / "catalog").mkdir()
prepare(folder, work / "catalog")
PY
```

## Time the survey cases

Allow CPUs 0, 1 and 2, several GiB of available RAM and temporary space
for the catalogs and their rewrites. The workers used separate CPU
affinities with starts staggered by about 71 seconds. Validation and
a single-job package rebuild shared the machine on CPU 0. Each worker
took many minutes. For lower peak memory, run the two halves sequentially
and report the scheduling change. Each output journal opens exclusively.

```bash
bash "$O/measure.sh" 0 "$run" &
job0=$!
sleep 71
bash "$O/measure.sh" 1 "$run" &
job1=$!
wait "$job0"
wait "$job1"
uv run --locked --offline --no-sync python -B "$O/verify.py" --measurements "$run"
```

## Replay downstream examples and control engines

This uses a separate uv project. Its initial sync may need network access.
All inputs are included locally or in the locked Specutils wheel.
The [consumer check](consumers.sh) validates both spectrum files and
the complete downstream journal against the archived observations.

```bash
mkdir "$run/consumers"
cp "$O/consumers.toml.txt" "$run/consumers/pyproject.toml"
cp "$O/consumers.lock.txt" "$run/consumers/uv.lock"
env -u PYTHONPATH uv sync --project "$run/consumers" --locked --python 3.12.16
bash "$O/consumers.sh" "$run"
bash "$O/spectra.sh" "$run"
bash "$O/engines.sh" "$run"
uv run --locked --offline --no-sync python -B "$O/verify.py" --controls "$run"
```

## Recheck semantics

```bash
export PYTHONPATH="$run/wheel-install:$PWD"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider \
    tests/test_ecsv.py tests/test_ecsv_read.py tests/test_native_buffers.py "$O/test_transitions.py"
uv run --locked --offline --no-sync python -B "$O/stress.py" > "$run/stress.jsonl"
cmp "$O/raw/stress.jsonl" "$run/stress.jsonl"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked --offline --lib
```

[Wheel build](dist.sh), [source rebuild](rebuild.sh), [upstream tests](upstream.sh)
and [complete suite](complete.sh) record the original machine's launch
commands. They use scratch paths, additional Lightkurve packages and a
Kepler fixture. Use separate paths when reproducing those launches.
The [staged MAD qualification](qualify.sh) preceded the [native digest
update](pin.py) already present in the frozen source. A different native
digest requires its own validation. The checked-in measurement scripts
and saved wheel do not require editing any allowlist.
