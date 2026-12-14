# Reproducing the SunPy comparison

Use the repository root, uv, CPython 3.12.16, and a Linux x86-64 host
with glibc 2.38 or later for the archived wheel. The benchmark expects
logical CPUs 1 and 2 to be available to `taskset`. Allow at least 2 GiB
of free memory for one process, plus room for the environment and output.
The measured program used Agg and local data. Font, plotting and platform
changes may cause a strict image mismatch.

## Audit the retained results

These commands require no SunPy installation or data download. The uv
environment must first have the repository's locked dependencies. Use a
non-optimized Python since the checks depend on assertions. The solver
and chart tests additionally need Z3 and Node.

```sh
O=docs/benchmarks/development228
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
uv run --locked python -B "$O/verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/prove.py"
uv run --locked --no-sync python -B -m pytest -p no:cacheprovider -q "$O/test_verify.py"
uv run --locked --no-sync python -B "$O/metrics.py"
uv run --locked --no-sync python -B "$O/check_chart.py"
```

[verify.py](verify.py) imports neither the benchmark runner nor Rastropy.
It reads the clocks, replays the schedules, recalculates ratios and
intervals, validates both package histories, compares XML and log records,
loads raw arrays without pickle, checks fingerprints and recomputes the
component arithmetic. [test_verify.py](test_verify.py) exercises corrupt
records and unreliable timings. The checksum list detects changes relative
to a trusted copy. It supplies no independent signature.

## Replay the corrected package

Download the [SunPy sample](https://media.githubusercontent.com/media/sunpy/data/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/AIA20110607_063302_0171_lowres.fits).
The original is a 973,440-byte FITS file from the Atmospheric Imaging
Assembly on NASA's Solar Dynamics Observatory. The data credit is
SDO/AIA and the AIA science team. See the [input record](../../data-discovery/sunpy-aia155/README.md)
and the [pinned example](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py).
The file itself stays outside this directory. Captured pixel arrays,
example outputs and selected intermediate coordinates remain available
for the audit.

```sh
O=docs/benchmarks/development228
R=$(mktemp -d)
A="$R/AIA20110607_063302_0171_lowres.fits"
curl --fail --location --output "$A" \
  https://media.githubusercontent.com/media/sunpy/data/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/AIA20110607_063302_0171_lowres.fits
uv run --locked --no-sync python -B "$O/input.py" "$A"
bash "$O/replay.sh" "$R/run" "$A" all
uv run --locked --no-sync python -B "$O/read_run.py" "$R/run" all
```

The script requires a **new output directory**. It checks the original
digest, copies the sample into a private directory, syncs the locked
[SunPy profile](project.toml.txt) with prereleases disabled and installs
the [corrected wheel](corrected/) into an isolated import path. The first
sync may require network access. The measurement uses the local sample,
disables Astropy network access and IERS updates and fixes thread counts.
The original run used the same dependency lock in an existing environment.
The script performs a fresh three-role check, then the requested comparison.
It emits a machine-readable summary in the new directory.

| Mode | Work after the correctness check |
| --- | --- |
| `gate` | Verify the captures and return |
| `measure` | One warmup per role and twelve balanced whole-example rounds |
| `components` | Compare live arrays, smoke test and measure all nine component cases |
| `all` | Run both measurement families |

The gallery includes FITS reading and both figure draws. On this host
a full comparison took many minutes. No download, clock, or speed
threshold can substitute for observing matching answers. Keep slow,
failed and interrupted runs. A fresh result can differ in timing
without invalidating its correctness check. Keep the pre-correction
[replay script](replay-before.sh) for historical analysis only.

## Package and process provenance

The [initial source manifest](source.json) binds 133 files to
[sources.tar.gz](sources.tar.gz). The [corrected manifest](corrected/source.json)
replaces exactly one file with [the audited wrapper](corrected/geometry.py.txt).
The two source distributions differ only in that file. The verifier checks
the wheel's package files, the native binary, and differences in the
installation record and generated CycloneDX timestamp and serial number.
The [clean rebuild](rebuild.sh) of the initial source distribution
reproduced all 58 package payloads. Local builds may generate different
binaries. Use the [project build instructions](../../../README.md) for
the current tree.

[tests.tar.gz](tests.tar.gz) covers the original test run.
[retested.tar.gz](retested.tar.gz) incorporates the shared buffer tests.
The corrected run also uses the [scalar-limit regression module](corrected/test_geometry_limits.py.txt).
[Historical launchers](corrected/complete.sh) refer to local paths for the
Kepler observation and pinned Lightkurve dependencies. The main process
used the installed wheel and checked its path. Some subprocesses load the
checkout. The native binary there was identical. To run just the changed
product tests in a current locked development environment use

```sh
uv run --locked python -B -m pytest -q tests/test_geometry.py \
  tests/test_geometry_limits.py tests/test_native_buffers.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked geometry
```

The original CPU 1 workflow, CPU 2 components and newer CPU 2 workflow,
CPU 1 components have separate records. A first corrected component driver
asserted CPU 1 and hardcoded CPU 2 in the result. Its original observations
are retained with the label error. [replication.py](corrected/replication.py)
records the actual affinity and wrapper hash. This repeat changes only
those journal fields. Use the corrected comparison for the current package.
