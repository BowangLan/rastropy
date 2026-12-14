# Repeat the table-coordinate study

Run commands from the repository root in a trusted checkout. Keep the
input files under their recorded paths. The uv commands below use the
project's locked environment. An uncached environment needs network
access during initial setup. The binary wheel requires CPython 3.12,
Linux x86-64 and glibc 2.38 or newer. The reference stack uses
Astropy 7.2.4 and NumPy 2.5.5. No PyPI release was made.

## Try the wheel

Use a separate uv environment for the archived package. The environment
must be on a compatible Linux x86-64 host.

```sh
O=docs/benchmarks/development225
uv run --no-project --python 3.12 --with "$O"/rastropy-*.whl --with astropy==7.2.4 --with numpy==2.5.5 python examples/crab_events.py
```

## Verify the retained evidence

```sh
O=docs/benchmarks/development225
uv sync --locked
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
uv run --locked --no-sync python -B "$O/verify.py" --early
uv run --locked --no-sync python -B "$O/verify.py"
uv run --locked --no-sync python -B "$O/metrics.py"
uv run --locked --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py"
uv run --no-project --with z3-solver==4.15.4.0 python -B "$O/prove.py"
```

The numerical and timing audit uses NumPy and the Python standard library.
It opens both output manifests, verifies the shared blobs, replays journal
order and checks source, package, runtime, input and dispatch identities.
The stored manifests use original paths. [bundle.py](bundle.py) copies
identical NPY content once per case and tier, under `primary/blobs`.
The audit resolves those copies by digest. Test summaries come from JUnit
records plus logs. The checksums detect changes relative to a trusted copy
of this directory. They are unsigned.

## Run new comparisons

Use fresh output directories. [replay.py](replay.py) checks the archived
wheel and source digests, extracts the retained harness and installs the
wheel into the new directory with `uv pip`. It requires a populated project
environment and an offline uv cache. The example uses a new temporary
parent for every batch. The time series, memory workers and parity gates
are produced afresh. Run timing groups serially on an otherwise idle host.

```sh
O=docs/benchmarks/development225
out=$(mktemp -d)
uv run --locked --no-sync python -B "$O/replay.py" check "$out/check"
cmp "$out/check/differential.json" "$O/raw/differential.json"
uv run --locked --no-sync python -B "$O/replay.py" columns "$out/columns"
uv run --locked --no-sync python -B "$O/replay.py" survey "$out/survey"
uv run --locked --no-sync python -B "$O/replay.py" columns "$out/first" --earlier
```

The default final schedule requires logical CPU 1. The initial survey used
CPU 0. The driver leaves thread limits at one and checks the release
binary. Repetitions, seeds and timeouts are defined in [campaign.py](campaign.py).
Performance observations belong to the host and measurement window.
An exact time match across machines or runs is implausible.

For actual Gammapy calls, use the separate Gammapy 2.2 profile. The
[project](gammapy-project.toml.txt) and [lock](gammapy-uv.lock.txt)
retain the original machine's absolute wheel path. On another machine
install the matching release from PyPI. The following creates a portable
environment with the same direct version pins. New dependency resolution
may differ from the retained lock. The driver includes the EventList
source digest for comparison.

```sh
mkdir "$out/gammapy"
sed 's|gammapy @ file:///[^"]*|gammapy==2.2|' "$O/gammapy-project.toml.txt" > "$out/gammapy/pyproject.toml"
uv sync --project "$out/gammapy"
uv run --project "$out/gammapy" --no-sync python -B "$O/replay.py" events "$out/events"
```

No network is needed for the observations. The original files are the
[SDSS catalog](../development210/inputs/sdss-dr7qso.dat.gz) and four
[H.E.S.S. event lists](../../data-discovery/gammapy-input146/README.md).
Both are checked against pinned SHA-256 values. The data providers'
licenses and attribution conditions apply.

## Source and test provenance

Each build directory contains a wheel, source distribution, benchmark
source archive and Python test archive. The initial and final source
snapshots differ in `src/rastropy/coordinates/_batch.py`. The test snapshots
differ in `tests/test_sky_table_columns.py`. Both have the same native
library. [dist.sh](dist.sh), [final_dist.sh](final_dist.sh) and
[final_rebuild.sh](final_rebuild.sh) record the actual build operations.
Use a separate checkout with empty output paths for these scripts.
The [MAD qualification](qualify.sh) ran in an isolated package copy
before the binary digest was added to the two release lists.

```sh
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -m pytest -q tests/test_sky_table_columns.py tests/test_sky_degree_columns.py tests/test_sky_batch_benchmarks.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked
```

[Full suite](final_full.sh) records additional local fixtures for Kepler
and an isolated Lightkurve environment. Those historical paths and CPU
numbers are host-specific. The native hash guard deliberately detects a
different toolchain build. [measure.sh](measure.sh) records the downstream
and scale campaign. [finish.sh](finish.sh) captures generic artifacts and
runs the independent audit tests. The optional limit and differential
drivers are standalone checks using the installed wheel in the path
defined in [limits.py](limits.py). A fresh release with changed paths or
binary digests requires new provenance. Never overwrite historical reports
with new samples.
