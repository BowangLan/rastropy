# Reproduction and limitations

The [Lightkurve example](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
and [Astropy BLS documentation](https://docs.astropy.org/en/stable/timeseries/bls.html)
motivate two separate experiments. One uses measured fluxes from a real
planet search. The other varies sample count and period-grid size under
controlled conditions. [Workflow selection](../../workflow-mix.md) describes
the broader ten-project panel and the supporting literature.

## Inspect the archived run

Use the project root, Python 3.12 and the locked uv environment. Reading the
archive requires NumPy and enabled Python assertions. The reader runs the
frozen comparator after checking its digest against the source snapshot.
It never executes the notebook or installs the archived binary.

```sh
O=docs/benchmarks/development215
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
uv run --locked --no-sync python -B "$O/verify.py" > /tmp/transit-audit.json
diff -u "$O/AUDIT.json" /tmp/transit-audit.json
uv run --locked --no-sync python -B -m pytest -q "$O/test_verify.py"
```

The SHA list detects changes relative to this checkout. It provides no
external attestation of the host or the physical elapsed times. The
[reader](verify.py) independently reconstructs randomized orders, pairs
rounds, recalculates medians and confidence intervals, checks input and
runtime identities and validates array content, types, layouts and digests.
[Negative tests](test_verify.py) change timings, caller state and output
bytes, including an alteration of both implementations with updated hashes.

[The numerical model](numerical.py) rebuilds synthetic inputs from the RNG
seed. For each grid it enumerates every duration and eligible window at
period indices 0, 1, floor(N/20), floor(N/3), floor(N/2), N−2 and N−1.
It uses ordered NumPy accumulation, direct division and no pruning. It
checks all seven score and fit fields byte for byte. This samples the
period axis. The full arrays at every period are compared between the
implementations. These checks share NumPy and the host's arithmetic.
The [independent counting example and conditional bound](PRUNING.md)
describe separate evidence.

## Run the library

Use a fresh output directory. The archived wheel targets CPython 3.12 on
x86-64 Linux with glibc 2.38 or later. It is a development build under
version 0.13.0, so compare its SHA when choosing among local builds.
For source builds use a Rust toolchain and uv. The project lock also
provides maturin, pytest and Ruff.

```sh
uv sync --locked
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -B -m pytest -q tests/test_transit*.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
```

For a matching wheel run from the root of the measured checkout, including
its benchmark sources, in a POSIX shell. On machines with a different
CPU set, choose allowed CPU numbers. All output paths must be new.

```sh
O=docs/benchmarks/development215
D=$(mktemp -d)
uv pip install --no-deps --target "$D/wheel" "$O"/*.whl
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$D/wheel"
uv run --locked --no-sync python -B "$O/differential.py" "$D/stress.json"
uv run --locked --no-sync python -B "$O/upstream.py" "$D/astropy.json"
uv run --locked --no-sync python -B "$O/upstream.py" "$D/candidate.json" --candidate
for size in medium large super; do
  repeats=5
  if [ "$size" = medium ]; then repeats=9; fi
  taskset -c 1 uv run --locked --no-sync python -B -m benchmarks.run \
    --cases transit_search transit_search_snr --tier "$size" \
    --repeats "$repeats" --warmups 1 --seed 20261206 --allow-expensive \
    --memory --max-memory-mib 2048 --timeout 5400 \
    --events-dir "$D/events" --parity-artifacts-dir "$D/arrays" \
    --output "$D/$size.json"
done
OMP_NUM_THREADS=3 RAYON_NUM_THREADS=3 taskset -c 0-2 \
  uv run --locked --no-sync python -B "$O/scaling.py" "$D/scaling"
```

The example above runs cases sequentially. For the actual placement and
options see the saved [launch commands](raw/launch.sh),
[initial matrix](raw/measure.sh), [confirmation](raw/confirm.sh) and
[scaling run](raw/scale.sh). These are records of a particular machine's
paths and cache layout. The Python tests used a separate optional library
path, detailed in [checks.sh](raw/checks.sh) for the initial run and
[controlled.sh](raw/controlled.sh) for the final run. The [state investigation](STATE.md)
explains the changed test fixture. [Rebuild](rebuild.sh) checks
package payloads from an independently built source archive. The
[import check](imports.sh) scans the 49 retained source files without
running their code. The original binaries, lock, source and test snapshots
are integral to the results.

## Offline Kepler-69 notebook

Keep the earlier [saved MAST files](../development209/raw/) in their repository
location. [data.json](notebook/data.json) pins the search table and 17 FITS
files. [prepare.py](prepare.py) creates the two numerical inputs and records
Astropy's raw numerical outputs using the same table and FITS files. The
second grid uses the original first-planet mask. The [archive](prepared.tar.gz)
lets the numerical experiment run without Lightkurve or a network.

```sh
unset PYTHONPATH
uv sync --locked --project "$O/notebook"
PY="$O/notebook/.venv/bin/python"
uv run --no-project --python "$PY" python -B "$O/prepare.py" "$D/prepared"
taskset -c 0 uv run --no-project --python "$PY" python -B "$O/notebook/measure.py" \
  --output "$D/replay" --wheel "$O"/*.whl --rounds 5 --warmups 1 --seed 20261213
```

The measured [notebook](notebook/exoplanets-identifying-transiting-planet-signals.ipynb)
retains all 17 code cells in order. A saved MAST response replaces the live
query, downloads read the local cache, network access is blocked by the
replay hooks and IPython uses a noninteractive backend. Each role starts
a fresh process with an isolated home and configuration. Its clock includes
imports, validation, plotting, capturing scientific state, serialization and
shutdown. It excludes wheel installation and parent-side comparison.
Cell clocks measure execution inside the runner and exclude separate state
capture. The two search cells also contain Lightkurve work and plotting.
Repeated process launches can benefit from the operating system's file cache.

Each candidate uses the original classes and scoped acceleration for
transits, clipping and binning with indexed slicing. Saved state includes
two search dispatches, one clipping operation, two accepted gap checks, 21
index operations and 21 default-mean reductions. Four index and four
reduction decisions use the reference implementation. The reader verifies
restoration and the recorded fallback counts for every candidate. It checks
the compressed [content-addressed outputs](notebook-outputs.tar.gz) against
all role receipts. This observation policy covers numerical data, captured
objects, outputs and plots. It leaves arbitrary Python object graphs, GUI
interaction, live archive behavior, external effects and hidden state open.

## Interpreting uncertainty

The host is a shared three-vCPU x86-64 Linux environment reporting AMD EPYC.
Pinning limits migration. It does not reserve physical cores, cache, host
bandwidth or CPU frequency. The six initial matrix runs shared the host
with the notebook and later validation work on separate logical CPUs.
The 31-round medium confirmation runs both objectives sequentially after the
larger cases and integrated tests. The separate worker experiment runs last.

Each block shuffles two originals and the candidate, excludes warmup and
resamples complete blocks with replacement. Intervals are paired percentile
intervals for the ratio of medians, using 2,000 resamples for the matrix
and 10,000 for the notebook and scaling diagnostics. Five measured blocks
provide limited precision. They do not bound run-to-run or host-to-host
systematics. No automated retries or selective deletion of slow samples.

For the generated matrix the original/control median ratio must be within
5% of one. The candidate effect must exceed both 5% and twice the observed
control drift, and its interval must exclude one. Both the point screen and
the stronger full-interval control check are reported. The latter requires
the entire control interval within [0.95, 1.05]. An unstable result remains
inconclusive. Memory columns use separate fresh-process peak RSS measurements
and include setup. They are not incremental allocation counts. The numerical
and notebook timing rows are separate from the workflow vote criteria.
