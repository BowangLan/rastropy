# Copying high-energy astronomy products

The [copy contract](../../metadata-copies.md) explains when a script can
use the Rust path and why a sequence of ordinary Python integers admits
a shortcut. The [method](METHOD.md) defines the workloads and timing
rules. The [Fermi report](REPORT.md) covers table copies, including
controls on the original FITS columns. For interactive comparisons,
open [results.html](results.html) locally.

**All 12 Fermi timing comparisons were inconclusive.** The two stock
calls varied beyond the predeclared range in every case. On all 3,776,789
events, copying the original table took a median of 1.48 seconds in
stock Astropy and 1.78 seconds with the scope. The spectrum with a
tuple of IDs took 1.62 seconds and 19.53 milliseconds respectively.
With a NumPy array, stock Astropy took 3.98 milliseconds. These are
observations from one shared host. Neither a speedup nor a slowdown
cleared the stock control. The ordinary event copy and the NumPy
case are important limits on extrapolation.

## How to read the measurements

A table with a long container of Python integers is a special case.
The scope counts one dictionary traversal even if all expensive leaf
objects are copied by Python. Its time includes installing and restoring
the hooks. The local class can avoid installing hooks. Its small
metadata and array examples use inherited copying. Compare stock and
candidate on the same representation first. If you control the data
layout, also compare absolute times against a contiguous NumPy array.

The [upstream comparison](upstream.json) used the installed Astropy 7.2.4
tests for Table, NDData and metadata. Both runs had 3,122 passes,
154 skips and 14 expected failures. All 3,290 distinct test names,
outcomes and skip or expected failure messages matched. Five warnings
were reported per run. This check did not compare the warning contents,
test runtimes or the random examples drawn by Hypothesis. The scoped run
recorded 4,595 native dictionary traversals, zero recorded fallbacks and
successful restoration. Skips, including tests requiring optional
packages, provide no pass evidence.

The [Gammapy check](crab.json) uses the full tutorial with Astropy imports
and compares against [earlier science digests](reference.json). The
[observer](capture.py) records selected fields and identity relations.
The [comparator](check_crab.py) validates all referenced arrays and
checks the verified FITS headers separately from their data. One pair
with instrumentation provides correctness evidence only. The [ten-project
assessment](../../workflow-mix.md) keeps its original denominator. No
copy benchmark adds weight to the Gammapy result.

Both fits succeeded and both test statistics matched the independent
reference exactly. All 19 science checkpoints matched, including 152
distinct selected arrays with 45,144 elements. Both runs emitted identical
standard output, captured warnings and eight PNGs. The five saved products
differed in their raw bytes. All 112 FITS HDUs passed both checksum checks
and had identical data blocks. Creation times and related checksums
accounted for the file differences. Fifteen raw checkpoint records
differed at 414 fields, including generated names, creation times and
checksum fields. The scope handled 18 dictionary copies and restored
the original bindings. This leaves substantial work outside the scope.

## Interrupted worker

The [first batch](interruption.json) finished nine cases before the
driver exited with status 143 while copying the largest list. The last
logged round was warmup. No partial JSON record was saved. There is
no evidence establishing the cause or the exact operation in progress.
We left the nine completed cases untouched and started a fresh process
for each of the remaining three cases, beginning with the largest list.
The command, options, inputs, order and seeds for each worker stayed
the same. The report excludes the interrupted process. No result was
repeated in response to a timing or a failed control.

## Inspect the published evidence

Run these commands from the repository root with the locked environment
installed. They require no survey data. They check the recorded hashes
and controls and recompute the report. They cannot independently establish
the truth of a worker's measurements or the completeness of the observer.
The raw input and output products stay outside the repository.

```bash
study=docs/benchmarks/development276
export PYTHONPATH="$PWD"
uv run --locked --no-sync python "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python "$study/verify_archive.py"
node "$study/check_chart.mjs"
```

To check the [symbolic obligations](prove.py) and run the bounded graph
comparison, use the following commands. The first needs the solver in
the uv cache or access to the package index.

```bash
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_metadata{_graphs,_copy}.py
```

## Repeat the calculations on Linux

Use a clean checkout and start a Bash session in its root. The
[measured revision](https://github.com/BowangLan/rastropy/commit/a8cd8b5f7e4a730f27946c15e3a814c90cec2878)
contains the library and both workloads. Later analysis files in this
directory provide the offline checks. Use an available logical CPU for
`cpu`. Allow space for two Python environments, the Rust build and a
354 MiB photon file. Reserve several GiB of free memory for the largest
copy. The downloader requires curl and verifies every file by SHA-256.
The tutorial runs third-party Python from the pinned
[Gammapy source](inputs.json). Leave assertions enabled in all workers.

```bash
set -euo pipefail
unset PYTHONPATH PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
study="$PWD/docs/benchmarks/development276"
out=$(mktemp -d)
cpu=1
uv sync --locked --python 3.12.16 --extra benchmark-data
uv sync --locked --project "$study/consumer" --python 3.12.16
uv run --locked --no-sync maturin build --release --locked \
  --interpreter "$PWD/.venv/bin/python" --out "$out/wheels"
uv --no-cache pip install --no-deps --link-mode=copy --reinstall \
  --target "$out/install" "$out"/wheels/*.whl
cmp "$out/install/rastropy/"*.so <(unzip -p "$out"/wheels/*.whl 'rastropy/*.so')
uv run --locked --no-sync python -B - "$out/install" <<'PY'
import sys
from pathlib import Path
for p in Path("src/rastropy").rglob("*.py"):
    assert p.read_bytes() == (Path(sys.argv[1]) / p.relative_to("src")).read_bytes()
PY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0
export MPLBACKEND=Agg TZ=UTC SOURCE_DATE_EPOCH=1483228800
export GAMMAPY_DATA="$out/input"
uv run --locked --no-sync python -B "$study/fetch.py" "$GAMMAPY_DATA"
```

For just one dataset use `--only crab` or `--only fermi` with the downloader.
Run the following sections separately. Keep the same session variables.

### Original Astropy test cases

```bash
mkdir "$out/upstream"
for mode in stock scope; do
  PYTHONPATH="$out/install:$PWD" uv run --locked --no-sync python -B \
    "$study/upstream.py" "$mode" "$out/upstream"
done
uv run --locked --no-sync python -B "$study/compare_upstream.py" "$out/upstream"
```

The [comparison](compare_upstream.py) requires matching identifiers and
reasons in the two local JUnit files. Their raw hashes include run times
and host details and will vary between runs.

### H.E.S.S. Crab spectrum

```bash
for arm in A C; do
  (
    export MPLCONFIGDIR="$out/mpl-$arm"
    if [ "$arm" = C ]; then export PYTHONPATH="$out/install"; fi
    mkdir "$out/$arm"
    cd "$out/$arm"
    taskset -c "$cpu" uv run --no-sync --locked --project "$study/consumer" \
      python -B "$study/crab.py" "$arm" gate "$out/install" >stdout.txt 2>stderr.txt
  )
done
uv run --no-sync --locked python -B "$study/check_crab.py" "$out" > "$out/crab.json"
```

Each arm takes several minutes. The checks require the recorded statistics
and science digests exactly. Differences in platform, installed wheels,
numerical libraries and plotting fonts may prevent reproduction. Inspect
the failed check before interpreting any mismatch.

### Fermi LAT tables

```bash
bash "$study/measure.sh" "$GAMMAPY_DATA/fermi-w448.fits" "$out/install" "$out/calls" "$cpu"
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/report.py" "$out/calls"
```

The [runner](measure.sh) launches twelve sequential processes, each using
the [same validation protocol](fermi.py). It stops at the first failed
check. Keep interrupted outputs separate from completed series.
Compare the new report with the published one using the same decision
rule. Timings, memory use, compiler output and confidence limits can vary.
