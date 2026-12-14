# Reproduce the coordinate export evidence

Use Bash in the repository root. The archived development wheel targets
CPython 3.12 on Linux x86-64 with glibc 2.38 or newer. The benchmark
pins Python 3.12.16. The original build used uv 0.13.13 and Rust
1.100.1. Use SHA-256 to identify this build because other development
builds have the same package version.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development233"
W="$PWD/docs/benchmarks/development231"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
```

## Offline audit

No survey download is needed to verify the archived observations. Retain
the neighboring development226 masks and development229 release records.
The verifier checks source and test maps, wheel and sdist contents, rebuild
payloads, validation results including the outstanding failure, raw timing
order, identities, output records, medians and paired intervals. The
manifest detects changes relative to the archive. It cannot establish
publisher authenticity or independently reproduce the observations.

```bash
(cd "$O" && sha256sum -c SHA256SUMS)
uv run --locked --offline --no-sync python -B "$O/verify.py"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py"
python -B -S "$O/check_chart.py"
```

Node is used only by the last command. To rebuild the tables and
interactive plot from the checked audit, use
`python -B -S "$O/metrics.py"`. The verifier requires assertions enabled.
The [mutation tests](test_verify.py) check changes to dispatch, timestamps,
roles, identities, output hashes and warnings as well as missing or
duplicated observations.

## Survey replay

Provide the two original inputs or download them as follows. The runner
checks both SHA-256 hashes before use. Reserve 2 GiB of disk space beyond
the environment for originals and scratch data, plus memory for several
copies of formatted strings. Use CPUs 0, 1 and 2 for measurement. The
preparation stage uses CPU 2 for the recorded dispatch check. Fresh
Astropy reference exports and measurements can take tens of minutes.

```bash
work=$(mktemp -d)
run="$work/replay"
sdss="$work/Superset_DR12Q.fits"
ztf="$work/ztf-dr24-npix558.parquet"
curl --fail --location --proto '=https' \
  https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits -o "$sdss"
curl --fail --location --proto '=https' \
  https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet -o "$ztf"
echo "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84  $sdss" | sha256sum -c -
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $ztf" | sha256sum -c -
uv run --locked --offline --no-sync python -B "$O/replay.py" "$sdss" "$ztf" "$run"
uv run --locked --offline --no-sync python -B "$O/verify.py" --measurements "$run"
```

[Replay](replay.py) requires a new directory and writes all observations
there. It runs [plain Astropy](reference.py), installs the archived wheel
in an isolated target, verifies the [oracle](oracle.py), runs the
[preflight](gate.py), exercises the warning, size and stress matrices and
launches one worker per tier with [measure.sh](measure.sh). Timings are
recomputed from the new journals. Adding `--prepare-only` to the replay
command skips timing and the last verification command can be omitted.
To reuse previous reference exports supply `--reference "$old/reference"`.
The SHA-256 and lengths of all three files are always checked.

The recorded study ran the stages separately with staggered workers.
The one-command preparation path was checked using the original saved
reference files. The replay starts its three measurement workers together.
Load and scheduling can differ. Use the exact archived
[driver](../../../benchmarks/coordinate_export.py). If the checkout
has advanced, extract [sources.tar.gz](sources.tar.gz) and
[tests.tar.gz](tests.tar.gz) in a separate scratch copy of this repository
with the study directories still present. Preserve any working edits.

## Additional tests and proof

After replay, the following uses the isolated target. The proof requires
Z3. Allow the first invocation to populate the uv cache.

```bash
export PYTHONPATH="$run/wheel-install:$PWD" PYTHONHASHSEED=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$run/proof.json"
cmp "$run/proof.json" "$O/raw/proof.json"
bash "$O/focus.sh" "$run"
bash "$O/upstream.sh" "$run"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked --offline --lib
```

The full run in [complete.sh](complete.sh) includes a separate Kepler
file and Lightkurve environment at the recorded machine's paths. The
[processor-state control](ambient.py) uses that checkout's wheel target
and imports `test_guard_ambient` via `PYTHONPATH` including `$PWD/tests`.
See the [preserved failure](PROOF.md#full-suite-failure-retained).
[Qualification](qualify.sh), [build](dist.sh) and [rebuild](rebuild.sh)
show the original staging commands. These scripts have fixed output
paths and should be read before using them in a fresh scratch copy.
All 62 installed package files [matched](raw/rebuild.json) on this host.
Other toolchains may produce different machine code.

## Published examples and code scan

Use the environment variables established above and the neighboring
locked consumer profile for the Photutils check. The static scan reads
the ten unextracted source distributions listed in
[releases.json](../development229/releases.json), checking each digest.

```bash
consumers="$work/consumers"
mkdir "$consumers"
cp "$W/consumers.toml.txt" "$consumers/pyproject.toml"
cp "$W/consumers.lock.txt" "$consumers/uv.lock"
env -u PYTHONPATH uv sync --project "$consumers" --locked --python 3.12.16
"$consumers/.venv/bin/python" -B "$O/consumers.py" "$sdss" > "$run/consumers.json"
cmp "$run/consumers.json" "$O/raw/consumers.json"
uv run --locked --offline --no-sync python -B -S "$O/incidence.py" \
  benchmark-results/workflow229/sources > "$run/incidence.json"
cmp "$run/incidence.json" "$O/raw/incidence.json"
```

For the last two commands first obtain the sources using the
[earlier survey instructions](../development229/REPRODUCE.md).
The scan excludes paths named tests, test, docs, examples or benchmarks
and files named test_*.py or *_test.py. It records untyped syntax only.
The [observed syntax warnings](raw/incidence.log) originate in the
third-party source text.
