# Reproducing the DESI study

Use Bash from the repository root. The recorded toolchain was CPython
3.12.16, uv 0.13.13 and Rust 1.100.1 on x86-64 Linux. The archived
wheel targets CPython 3.12 and glibc 2.38 or later. Leave assertions
enabled. Install Node for the interaction check. Use a clean checkout
or a separate scratch copy if you have changed the repository.

## Audit the saved study

These steps check the trusted local snapshot and regenerate the numerical
summaries. The audit requires the adjacent
[consumer project](../development231/consumers.toml.txt) and its
[lockfile](../development231/consumers.lock.txt). It does not download
DESI data. Checksums detect changes relative to this copy. They do not
authenticate its origin.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development234"
P="$PWD/docs/benchmarks/development231"
work=$(mktemp -d)
(cd "$O" && sha256sum --check SHA256SUMS)
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --offline --no-sync python -B "$O/verify.py" > "$work/audit.json"
cmp "$work/audit.json" "$O/AUDIT.json"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py"
python -B -S "$O/metrics.py"
python -B -S "$O/check_chart.py"
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
```

The [arithmetic checks](proof.py) use a standalone solver dependency.
The first run can fetch it from the package index.

```bash
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/proof.json"
cmp "$work/proof.json" "$O/raw/proof.json"
```

## Repeat the experiment

The [measurement design](design.md) fixes Linux CPU 2 and one numerical
thread. Allow access to that CPU and space for both FITS files (about
1.55 GB), the two environments and work files. The original machine
had approximately 8 GB of memory. Page cache and system load affect
wall times. Use the same shell and a new output directory for every
attempt. Run with `RASTROPY_DISABLE_ACCELERATION` unset.

```bash
inputs="$work/inputs"
profile="$work/profile"
run="$work/run"
mkdir "$inputs" "$profile"
cp "$P/consumers.toml.txt" "$profile/pyproject.toml"
cp "$P/consumers.lock.txt" "$profile/uv.lock"
env -u PYTHONPATH -u VIRTUAL_ENV -u UV_PROJECT_ENVIRONMENT \
  uv sync --locked --project "$profile" --python 3.12.16
curl --fail --location --proto '=https' \
  'https://data.desi.lbl.gov/public/edr/spectro/redux/fuji/healpix/sv3/dark/260/26065/coadd-sv3-dark-26065.fits' \
  -o "$inputs/coadd-sv3-dark-26065.fits"
curl --fail --location --proto '=https' \
  'https://data.desi.lbl.gov/public/edr/spectro/redux/fuji/healpix/sv3/dark/260/26065/redrock-sv3-dark-26065.fits' \
  -o "$inputs/redrock-sv3-dark-26065.fits"
(cd "$inputs" && sha256sum --check - <<'HASHES'
d6897d9c0502df1863865dd559f7ec356eaf175f9a1b4f0b35b852def44b5013  coadd-sv3-dark-26065.fits
b1191b555b01ba13a79caa90035dd06e7f853a73b5834d349739f8781fb6df46  redrock-sv3-dark-26065.fits
HASHES
)
uv run --offline --locked --no-sync python -B "$O/replay.py" "$inputs" "$profile" "$run"
uv run --offline --locked --no-sync python -B "$O/verify.py" --measurements "$run/measure.jsonl"
```

After setup the [driver](replay.py) works offline. It first reconstructs
the inputs and converted values from FITS bytes, then runs the original
Astropy and Specutils environment. It installs the archived wheel into
`$run/wheel-install` for the separate candidate checks. Both stages
must match the saved observations before timing can start. Inspect
`$run/estimates.json` for the new ratios and intervals. They can differ
from the archived results.

For a correctness-only replay, append `--prepare-only` to the
`replay.py` command and omit the final measurement check. We exercised
that option on the cached input pair and pinned profile in a fresh
destination. The recorded timings came from separate calls to the
same [stage launcher](measure.sh). The [raw journals](raw/measure.jsonl)
retain all warmups and trials.

## Other checks

After either replay, use the same installed wheel for the focused and
upstream tests. Rust tests use the source tree.

```bash
bash "$O/focus.sh" "$run"
bash "$O/upstream.sh" "$run"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --offline --locked --lib
```

If the checkout has moved on, extract [sources](sources.tar.gz) and
[tests](tests.tar.gz) into an empty scratch tree and preserve both study
directories at their paths relative to the root. See the [source
manifest](source.json) and [test manifest](tests.json) for the contents.
The [wheel build](dist.sh), [source rebuild](rebuild.sh) and [MAD
qualification](qualify.sh) scripts record the original fixed scratch
paths. Use a separate tree for those operations to avoid overwriting
the saved study. The original [full-suite command](complete.sh) also
uses a separate Lightkurve environment and Kepler file under `/tmp`.
The two DESI files alone are sufficient for the spectral replay.
The [validation notes](PROOF.md) explain the limits of these checks.
