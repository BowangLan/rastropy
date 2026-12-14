# Verification of the numeric time paths

The measurement used the [implementation](https://github.com/BowangLan/rastropy/commit/5d0337e84f90c8ae591741a43742bfa7311db00a)
and [benchmark code](https://github.com/BowangLan/rastropy/commit/742fffee52927fa4b910ab62c9b4ec3d0f0e9b7b)
from this repository. The local release build used Linux x86-64,
CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5, PyERFA 2.0.1.5 and PyArrow
23.0.0. All candidate workers used the same installed extension, SHA-256
`77b524f390e349d42e6fd0d3f90e787ecbd496166025df2803460ad919d23ce4`.
The editable binary compared equal to the wheel binary. A rebuild can
have a different digest.

| Check | Result |
|---|---|
| [Time string tests](../../../tests/test_time_text.py) against the installed wheel | 259 passed |
| [Benchmark controls](../../../tests/test_time_text_benchmark.py) | 19 passed including altered input, state, dispatch, timing, ordering and process records |
| [Upstream time tests](upstream.json) in two fresh processes | Each had 921 passes, 23 skips, 9 expected failures and one deselection. Recorded test event digests matched. |
| [SunPy 8.0.1](cdaweb.json) using the installed client | Five response cases matched including warnings, failures and columns |
| [Finite input sets](enumeration.json) | 1,322,743 inputs matched in 41 batches with 82 native dispatches |
| [Timed and gate workers](raw/clock.jsonl) | 120 matched across six cells. A separate smoke schedule of 40 workers also passed. |
| [CI at the benchmark commit](https://github.com/BowangLan/rastropy/actions/runs/49347590922) | Green on Python 3.11, 3.12 and 3.13. The 3.12 main run passed 20,905 tests with 992 skips, 389 passing subtests and 241 passing Rust tests. |
| Additional local checks | 982 statistics qualification tests passed with the new binary and libm pair. The optional CCDProc 2.5.1 profile passed 378 tests. The source archive check verified 155 files. |

These results overlap. CI and a locally qualified binary need not use
the same native routes. The [previous x87 observation](../development259/CHECKS.md#unresolved-local-failure)
in the separate time-series guard remains unresolved. No timing
conclusion follows from passing any of the parity checks.

## What was compared

The [finite check](enumerate_dates.py) covers every day in 1600–1999
as a TAI year and ordinal day, all one-to-six-digit decimal strings at
UTC 2016-12-31 23:59:60, and a 32,768-point grid of nanosecond fractions
at each of seconds 59 and 60. It compares the exact JD arrays, scale,
precision, format, custom string bytes, shapes, strides, flags and
whether each array owns its buffer, and checks unchanged inputs.
Each batch must execute both native routes and emit no warnings.
Enumeration is exhaustive only within the first two finite sets.
The [conditional reasoning](PROOF.md) describes further assumptions.

[Upstream tests](upstream.py) were run from 12 installed `astropy.time`
modules outside remote-data tests. Event digests include test names,
phases, outcomes and skip or expected-failure reasons. Most upstream
examples are too small to exercise the batch path.

The [SunPy check](cdaweb.py) calls the installed `CDAWEBClient._do_search`.
It replaces only the remote file listing. The local responses include
4,096 NEOWISE-derived start times, constructed one-second end times and
synthetic file names. It also checks an impossible date, a missing key,
an empty list and an absent file-description field. An empty list raises
`TypeError` while an absent field yields an empty table. We compare
column names and types, metadata, dtypes, dimensions, byte digests,
warnings and exception classes and messages. Three completed parses and
three ISO outputs recorded Rust dispatch. There is no live CDAWeb request.

## Repeat

Run from the repository root after the [setup and data fetch](METHOD.md).
The journal audit and report checks work without the survey files. The
Node check exercises all seven chart controls without network access.

```sh
study=docs/benchmarks/development260
sha256sum -c "$study/SHA256SUMS"
uv run --locked --no-sync python -m benchmarks.time_text audit --output "$study/raw/clock.jsonl" | cmp - "$study/summary.json"
uv run --locked --no-sync python "$study/publish.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync python -m pytest -q tests/test_time_text.py tests/test_time_text_benchmark.py
uv run --locked --no-sync python "$study/enumerate_dates.py"
for mode in A C; do
  uv run --locked --no-sync python "$study/upstream.py" "$mode" "benchmark-results/upstream-$mode.json"
done
cmp benchmark-results/upstream-A.json benchmark-results/upstream-C.json
```

The SunPy check requires the NEOWISE file. Install the optional client
in a temporary uv environment with the same Python and NumPy versions.

```sh
uv run --locked --no-sync python - <<'PY'
from pathlib import Path
import numpy as np
from pyarrow.parquet import ParquetFile
from benchmarks.time_objects import DATA, WISE, sha

path = Path("benchmark-results/inputs") / WISE
assert sha(path) == DATA[WISE][0]
with ParquetFile(path) as file:
    batch = next(file.iter_batches(columns=["mjd"], batch_size=4096, use_threads=False))
    np.savez("benchmark-results/sample.npz", mjd=batch.column(0).to_numpy())
PY
uv run --locked --no-sync --with 'sunpy[net]==8.0.1' --with numpy==2.5.5 python "$study/cdaweb.py" benchmark-results/sample.npz
```
