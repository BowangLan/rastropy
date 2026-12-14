# Reproducing the ZTF ordering study

Run Bash from the repository root. This study used x86-64 Linux with
glibc 2.39, CPython 3.12.16, uv 0.13.13, Rust 1.100.1, Astropy 7.2.4,
NumPy 2.5.5 and PyArrow 23.0.0. The wheel targets glibc 2.38 and later.
Use the included wheel to reproduce the binary identity. CPU 2 must be
available to the benchmark. Some tests also use CPUs 0 and 1. Keep
Python assertions enabled. Node exercises the plot controls. An initial
dependency sync and data retrieval need the corresponding cache or network.

## Check the archived experiment

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development245"
work=$(mktemp -d)
unset PYTHONPATH RASTROPY_DISABLE_ACCELERATION
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv sync --locked --no-install-project --python 3.12.16 --extra benchmark-data
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv run --offline --locked --no-sync python -B "$O/verify.py" > "$work/check.json"
cmp "$work/check.json" "$O/AUDIT.json"
uv run --offline --locked --no-sync python -B -m pytest -q \
  -p no:cacheprovider "$O/test_verify.py"
python -BS "$O/recurrence.py" > "$work/recurrence.json"
cmp "$work/recurrence.json" "$O/raw/recurrence.json"
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
```

The [verifier](verify.py) recomputes the ordered source and test manifests,
compares the wheel, sdist and independent rebuild, and checks the frozen
admissions, journal layout and every measurement against the reference
outputs. The 168 verifier tests include altered observations, invalid
schedules, incorrect restoration, changed inputs, mismatched hosts, control
boundaries and existing replay directories. A successful audit verifies
the saved evidence, including any reported failure. Inspect
`full_suite_passed` and `tests.complete` before interpreting it as a clean
test run. A checksum protects integrity relative to a trusted copy. It
cannot independently attest that the worker, host or clock was honest.

## Run the benchmark on the observed data

Use an existing local shard or retrieve the same file from [IRSA](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/).
It is about 247 MB. Reserve memory for input and result arrays, the
reference structured temporary, validation and Arrow buffers. The full
tier ran on an 8 GB host. Allow tens of minutes, depending on hardware.
Keep the host otherwise idle.

```bash
Z="$work/npix558.parquet"
curl --fail --location --output "$Z" \
  https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $Z" | sha256sum --check
bash "$O/replay.sh" "$Z" "$work/observations"
```

[replay.sh](replay.sh) requires a new output directory. It installs the
archived wheel into an isolated target, makes separate stock and candidate
runs for each tier, checks them, and only then runs all five timing jobs.
The stock worker asserts that Rastropy is absent from its module cache.
The other workers check the local install root and native digest. For
each tier the stock and candidate checks must match the archived
permutation, five data columns and decoded source exactly. A new Linux
kernel string is allowed when it is consistent throughout the replay.
Fresh timings and the interactive view go into the new directory.
Results failing a control condition remain visible. No automatic retry
or selection of favorable trials occurs.

## Recheck the proof and wheel

```bash
uv run --locked --no-sync --with z3-solver==4.15.4.0 \
  python -B "$O/proof.py" > "$work/proof.json"
cmp "$work/proof.json" "$O/raw/proof.json"
install="$work/wheel-install"
uv pip install --offline --no-deps --target "$install" "$O"/*.whl
for job in finite bounds; do
  env PYTHONPATH="$install" uv run --offline --locked --no-sync python -B \
    "$O/$job.py" "$install" > "$work/$job.json"
  cmp "$work/$job.json" "$O/raw/$job.json"
done
env PYTHONPATH="$install" uv run --offline --locked --no-sync python -B \
  -m pytest -q -p no:cacheprovider tests/test_table_sort.py
bash "$O/focus.sh" "$work"
bash "$O/upstream.sh" "$work"
```

For the separate [Rubin Butler tests](test_butler.py), use the pinned
environment and existing ZTF shard.

```bash
mkdir "$work/butler"
cp "$O/butler.toml.txt" "$work/butler/pyproject.toml"
cp "$O/butler.lock.txt" "$work/butler/uv.lock"
uv sync --locked --no-build --python 3.12.16 --project "$work/butler"
bash "$O/butler.sh" "$work" "$Z"
```

The Lightkurve and optional pandas or plotting examples use the
[Lightkurve environment](../development211/notebook/pyproject.toml).
The optional oktopus import warning is unrelated to SearchResult.
The separate CCDProc run covers the two modules skipped in the base
environment.

```bash
mkdir "$work/lk" "$work/ccd"
cp docs/benchmarks/development211/notebook/{pyproject.toml,uv.lock} "$work/lk/"
uv sync --locked --project "$work/lk" --python 3.12.16
extras="$work/lk/.venv/lib/python3.12/site-packages"
bash "$O/surface.sh" "$work" "$install" "$extras"
env PYTHONPATH="$install" MPLBACKEND=Agg uv run --offline --locked --no-sync \
  python -B "$O/lightkurve_search.py" "$install" "$extras" > "$work/lightkurve.json"
cmp "$work/lightkurve.json" "$O/raw/lightkurve.json"
W="$PWD/docs/benchmarks/development244"
cp "$W/consumer.toml.txt" "$work/ccd/pyproject.toml"
cp "$W/consumer.lock.txt" "$work/ccd/uv.lock"
uv sync --locked --project "$work/ccd" --python 3.12.16
uv run --locked --project "$work/ccd" --with pytest==9.2.0 python -V
bash "$W/consumer.sh" "$work" "$work/ccd"
```

To repeat the syntax scan, fetch the [ten source archives](../development229/releases.json)
using [the previous scanner](../development229/packages.py) into a
separate directory. These checks read Python syntax without importing
the projects.

```bash
mkdir "$work/sources"
uv run --locked --offline --no-sync python -BS \
  docs/benchmarks/development229/packages.py "$work/sources" "$work/survey.json"
uv run --locked --offline --no-sync python -BS "$O/method_shapes.py" \
  "$work/sources" > "$work/methods.json"
cmp "$work/methods.json" "$O/raw/methods.json"
```

## Rebuild from source

Use a clean checkout at this snapshot. The release build scripts expect
`benchmark-results/workflow245-final` to be fresh. [sources.tar.gz](sources.tar.gz)
and [tests.tar.gz](tests.tar.gz) preserve the measured inputs. In a later
checkout extract them only in a separate work directory with the rest of
the repository, including the README, packaging tools and earlier studies.
The full suite uses the supplemental Lightkurve environment and the Kepler
FITS file from [the earlier replay](../development237/REPRODUCE.md).
Substitute your local paths for the two `/tmp` fixtures in [complete.sh](complete.sh)
in that separate directory.

```bash
export PYO3_PYTHON="$PWD/.venv/bin/python"
cargo test --locked --lib
cargo clippy --locked --all-targets -- -D warnings
uv sync --locked --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked -j 1'
D="$PWD/benchmark-results/workflow245-final"
mkdir -p "$D"
bash "$O/dist.sh"
bash "$O/rebuild.sh"
bash "$O/complete.sh"
env PYTHONHASHSEED=0 PYTHONPATH="$D/wheel-install:$PWD/tests" \
  taskset -c 0 uv run --locked --offline --no-sync python -B "$O/ambient.py"
```

The [ambient probe](ambient.py) writes a fresh journal with exclusive
creation. History fields can change even on a no-op path, so counts need
not reproduce exactly. The unrelated MAD admission digest was added to the
source after [960 checks](raw/qualify.log) on a staged copy. Its [pinning
script](pin.py) describes a one-time change already included in this source.
A different native digest needs its own checks. Do not add it merely to
make an assertion pass.
