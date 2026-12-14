# Replaying table stacking

Use Bash in a clean checkout at the project root. Keep Python
assertions enabled. The measured system was x86-64 Linux with
CPython 3.12.16, uv 0.13.13, Rust 1.100.1, glibc 2.38, three
logical CPUs and about 8 GB of memory. The benchmark requires
logical CPU 2. Test scripts use CPUs 0, 1 and 2. Use Node to check
the interactive display. Initial dependency sync and fetching data
need network access. Offline verification uses saved outcomes.
Keep the previous [stacking archive](../development238/REPORT.md)
in place. Its journal verifier is loaded twice, once per build,
after checking the original file's SHA-256.

## Verify archived results

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development239"
P="$PWD/docs/benchmarks/development231"
work=$(mktemp -d)
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/"*.sha256
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --offline --locked --no-sync python -B "$O/verify.py" > "$work/audit.json"
cmp "$O/AUDIT.json" "$work/audit.json"
uv run --offline --locked --no-sync python -B -m pytest -q \
  -p no:cacheprovider "$O/test_verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/proof.json"
cmp "$O/raw/proof.json" "$work/proof.json"
python -B -S "$O/check_chart.py"
```

These checks assume the archive itself is trusted. The verifier checks
the source and test archives, wheel and binary identities, the published
rebuild, test outcomes, study plans, reference states, observations,
controls, timing order, integer clock fields and recalculated intervals.
It also checks the old wheel against the final wheel. A hash can
authenticate saved bytes relative to a trusted digest. Repeating the
science calculations is a separate check.

**The complete suite failed one time-series guard test.** A successful
archive verification means its failure is preserved accurately. Use
`uv run --locked --no-sync python -B "$O/verify.py" --require-clean`
to require a passing suite. This command exits unsuccessfully on this
archive. [The control experiment](control.sh) records the commands and
host paths for investigating the discrepancy. It expects that wheel
installation directory and a fresh output location for `ambient.json`.

## Replay Fermi to a new destination

Keep the same shell. Start with the locked
[consumer dependencies](../development231/consumers.toml.txt)
and [lockfile](../development231/consumers.lock.txt).

```bash
mkdir "$work/inputs" "$work/profile"
cp "$P/consumers.toml.txt" "$work/profile/pyproject.toml"
cp "$P/consumers.lock.txt" "$work/profile/uv.lock"
env -u VIRTUAL_ENV -u PYTHONPATH -u UV_PROJECT_ENVIRONMENT \
  uv sync --project "$work/profile" --locked --python 3.12.16
curl --fail --location --proto '=https' \
  https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits \
  -o "$work/inputs/events.fits"
echo "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0  $work/inputs/events.fits" | sha256sum -c
unset RASTROPY_DISABLE_ACCELERATION
env OPENBLAS_NUM_THREADS=1 uv run --offline --locked --no-sync python -B \
  "$O/replay.py" "$work/inputs" "$work/profile" "$work/run"
uv run --offline --locked --no-sync python -B "$O/verify.py" \
  --measurements "$work/run/measure.jsonl"
```

The [driver](replay.py) checks the raw file independently, regenerates
reference observations without importing Rastropy, installs the archived
wheel in a fresh directory and checks every candidate product before
timing. Use `--prepare-only` on the driver to stop before measurements
and omit the `--measurements` command in that case. Binary reproduction
of the elapsed-time check assumes the tested extended-precision
`longdouble` environment. The recorded estimates for a new run will vary.

## Repeat ZTF, H.E.S.S. and boundary cases

H.E.S.S. uses [the four archived inputs](../../data-discovery/gammapy-input146/data/hess-dl3-dr1/data)
and [earlier input fingerprints](../development225/raw/hess.json).
The ZTF case downloads a 247,489,315-byte shard from IRSA. The program
checks the input file against its original SHA-256 before stacking.

```bash
install="$work/run/wheel-install"
curl --fail --location --proto '=https' \
  https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet \
  -o "$work/ztf.parquet"
bash "$O/survey.sh" "$work/ztf.parquet" "$install" "$work/ztf.jsonl"
env PYTHONPATH="$O" uv run --offline --locked --no-sync python -B - "$work/ztf.jsonl" <<'PY'
import json, sys, verify
from pathlib import Path
print(json.dumps(verify.check_survey(verify.journal(Path(sys.argv[1])), verify.sources()), indent=2))
PY
env OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0 PYTHONPATH="$install:$PWD" \
  uv run --offline --project "$work/profile" --locked --no-sync python -B \
  "$O/hess.py" "$install" > "$work/hess.json"
cmp "$O/raw/hess.json" "$work/hess.json"
env OPENBLAS_NUM_THREADS=1 PYTHONPATH="$install" \
  uv run --offline --locked --no-sync python -B "$O/boundaries.py" "$install" \
  > "$work/boundaries.json"
cmp "$O/raw/boundaries.json" "$work/boundaries.json"
env OPENBLAS_NUM_THREADS=1 PYTHONPATH="$install" \
  uv run --offline --locked --no-sync python -B "$O/word_patterns.py" "$install" \
  > "$work/encodings.json"
cmp "$O/raw/encodings.json" "$work/encodings.json"
```

## Compare builds and repeat the entire matrix

The [paired driver](paired.py) installs and runs the two archived
wheels in separate workers. It uses a fresh destination and checks
the stock results before recording the comparisons.

```bash
bash "$O/paired.sh" "$work/profile" "$work/inputs" "$work/pair.jsonl"
env PYTHONPATH="$O" uv run --offline --locked --no-sync python -B - "$work/pair.jsonl" <<'PY'
import json, sys, verify
from pathlib import Path
print(json.dumps(verify.paired(verify.journal(Path(sys.argv[1]))), indent=2))
PY
```

The [lower contention repeat](repeat.md) uses an additional fresh
installation and repeats Fermi and ZTF. Run it when other local
builds, measurements and tests have exited.

```bash
bash "$O/repeat.sh" "$work/repeat" "$work/inputs" "$work/profile" "$work/ztf.parquet"
```

## Run tests on the wheel

```bash
bash "$O/focus.sh" "$work/run"
bash "$O/upstream.sh" "$work/run"
bash "$O/ambient.sh" "$install"
export PYO3_PYTHON=$PWD/.venv/bin/python
cargo test --locked --lib
cargo clippy --locked --all-targets -- -D warnings
```

The [complete suite launcher](complete.sh) records host paths. For
a clean repeat, use the [Kepler study instructions](../development237/REPRODUCE.md)
to obtain its pilot file and locked Lightkurve environment. Substitute
the paths for `RASTROPY_BENCHMARK_KEPLER`, `site.addsitedir` and
`PYTHONPATH`. Keep the wheel identity check consistent with the chosen
installation path. The [distribution builder](dist.sh) and
[independent rebuild](rebuild.sh) expect empty scratch destinations.
The qualification and pin scripts preserve the original admission
procedure against the prior source. The current source already contains
the admitted binary digest.

With the additional Lightkurve environment available, repeat the
[public call survey](surface.sh) using the path to its site-packages
directory as the third argument. This uses the original release
ranking and checks both the base and extended dependency environments.

```bash
bash "$O/surface.sh" "$work" "$install" "$lightkurve_site_packages"
cmp "$O/raw/extended.json" "$work/extended.json"
cmp "$O/raw/surface.json" "$work/surface.json"
```
