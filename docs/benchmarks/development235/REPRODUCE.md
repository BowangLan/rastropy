# Replaying the Fermi LAT measurements

Use Bash at the repository root, with Python assertions enabled.
The measured environment used x86-64 Linux, CPython 3.12.16, uv
0.13.13 and Rust 1.100.1. The included wheel requires CPython 3.12
and glibc 2.38 or later. The archived solver run used Z3 4.15.4.
The raw mission-clock check needs a NumPy long double with at least
63 explicit significand bits. Install Node for the interactive checks.

## Verify the published data

Use a clean checkout or a separate scratch copy. Keep
[the consumer project](../development231/consumers.toml.txt) and
[its lockfile](../development231/consumers.lock.txt) in their original
relative paths. The first sync may download dependencies. The audit
uses saved outputs and requires no NASA download. These are integrity
checks relative to a trusted copy of this study.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development235"
P="$PWD/docs/benchmarks/development231"
work=$(mktemp -d)
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --offline --no-sync python -B "$O/verify.py" > "$work/audit.json"
cmp "$work/audit.json" "$O/AUDIT.json"
uv run --locked --offline --no-sync python -B "$O/confirm.py" "$O/raw/confirmation.jsonl" > "$work/second.json"
cmp "$work/second.json" "$O/CONFIRMATION.json"
uv run --locked --offline --no-sync python -B "$O/crosscheck.py"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider \
  "$O/test_verify.py" "$O/test_confirm.py"
python -B -S "$O/metrics.py"
python -B -S "$O/check_chart.py"
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
```

The [Z3 checks](proof.py) use one additional dependency. They can
fetch it on first use.

```bash
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/proof.json"
cmp "$work/proof.json" "$O/raw/proof.json"
```

## Rerun on the original event file

Use the same shell. The [file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
is 370,154,880 bytes. The original host had approximately 8 GB of
memory. Allow access to Linux CPU 2, leave
`RASTROPY_DISABLE_ACCELERATION` unset, and choose a new run directory
for each attempt. Timing depends on page cache and system load.

```bash
inputs="$work/inputs"
profile="$work/profile"
run="$work/run"
mkdir "$inputs" "$profile"
cp "$P/consumers.toml.txt" "$profile/pyproject.toml"
cp "$P/consumers.lock.txt" "$profile/uv.lock"
env -u VIRTUAL_ENV -u PYTHONPATH -u UV_PROJECT_ENVIRONMENT \
  uv sync --locked --project "$profile" --python 3.12.16
curl --fail --location --proto '=https' \
  'https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits' \
  -o "$inputs/events.fits"
echo "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0  $inputs/events.fits" | sha256sum --check -
uv run --offline --locked --no-sync python -B "$O/replay.py" "$inputs" "$profile" "$run"
uv run --offline --locked --no-sync python -B "$O/verify.py" --measurements "$run/measure.jsonl"
```

[The driver](replay.py) checks the benchmark file, input bytes, raw
clock reconstruction and locked profile. It runs a reference process
without Rastropy, then installs the study wheel into `$run/wheel-install`
before running the separate candidate check. All observations must
match before timing begins. The [first study](design.md) ran the
same [launcher](measure.sh) in separate stages. The offline preparation
replay used a fresh profile with the pinned lock inputs.

To stop after correctness checks, append `--prepare-only` to the
`replay.py` command and omit the measurement verification. The
[independent confirmation](confirmation.md) can run after either
type of replay. Let other builds and tests finish before starting it.

```bash
bash "$O/confirm.sh" "$run" "$inputs" "$profile" > "$run/confirmation.log"
uv run --locked --no-sync --offline python -B "$O/confirm.py" "$run/confirmation.jsonl"
```

## Release checks

Use the wheel installed by either replay for the differential tests,
upstream comparison and numerical stress checks.

```bash
bash "$O/focus.sh" "$run"
bash "$O/upstream.sh" "$run"
env PYTHONPATH="$run/wheel-install" uv run --locked --offline --no-sync \
  python -B "$O/stress.py" > "$work/stress.log"
cmp "$work/stress.log" "$O/raw/stress.log"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked --offline --lib
```

The [source](sources.tar.gz) and [test](tests.tar.gz) archives
contain the files from the [source manifest](source.json) and
[test manifest](tests.json). Restore in an empty scratch tree if the
current checkout has changed. Preserve the benchmark directories too.
The [build](dist.sh), [sdist rebuild](rebuild.sh), [separate numerical
qualification](qualify.sh) and [complete suite](complete.sh) commands
record the original scratch paths. Run those in separate workspaces
to avoid replacing saved study files. The qualification step stages
a pre-registration copy. The full suite also used a local Kepler
fixture and Lightkurve environment under `/tmp`. Neither is required
for the Fermi experiment.

## Check the final source edit

After timing, Clippy flagged a negated comparison on floats. The
[small change](raw/lint.patch) uses a positive test to keep rejecting
NaN fractions. The [comparison](raw/postcheck.json) records the
source digests and the installed package contents. To repeat it from
the final source tree on the measured toolchain, use the same shell.

```bash
export PYO3_PYTHON="$PWD/.venv/bin/python"
cargo clippy --offline --locked --all-targets -- -D warnings
uv run --offline --locked --no-sync maturin build --release --locked \
  --out "$work/post" --interpreter "$PYO3_PYTHON" -j 2
python -B -S "$O/postcheck.py" "$work"/post/*.whl > "$work/post.json"
cmp "$work/post.json" "$O/raw/postcheck.json"
```

All 64 installed package files matched, including the compiled extension.
The test and source snapshots describe the exact measured version. The
patch records the one source file edited after the timing freeze.
