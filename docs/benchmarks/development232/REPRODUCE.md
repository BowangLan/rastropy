# Reproduce the FITS study

Run these blocks in Bash from the repository root. Use assertions,
Linux x86-64, CPython 3.12.16 and glibc 2.38 or newer for the archived
wheel. The original environment used uv 0.13.13 and Rust 1.100.1.
For the first installation, populate the locked project environment.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development232"
W="$PWD/docs/benchmarks/development231"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
```

## Offline audit

After dependency setup, the following needs no external survey download.
It checks the frozen source and test maps, package contents, compiled
extension identity, validation outcomes, timing schedules, runtime
identities and all recorded outputs. It recomputes medians and paired
intervals from the journals. Node is used only to exercise the figure.

```bash
(cd "$O" && sha256sum -c SHA256SUMS)
uv run --locked --offline --no-sync python -B "$O/verify.py"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py"
python -B -S "$O/check_chart.py"
```

The audit requires the neighboring development230 visit catalog and
development231 consumer lockfiles in this repository. The figures and
tables regenerate with `python -B -S "$O/metrics.py"`. A checksum
confirms consistency with the manifest. It cannot authenticate the
publisher or independently recover data absent from the checkout.

## Primary replay

Download [the public SDSS superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits)
or supply an existing file matching the pinned digest. No survey file
is modified. Reserve at least 1 GiB of available disk for the input,
derived files and temporary output, plus the project environment.
The ZTF rows are already [archived](../development230/raw/visits.npz).

```bash
work=$(mktemp -d)
sdss="$work/Superset_DR12Q.fits"
run="$work/replay"
curl --fail --location --proto '=https' \
  https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits -o "$sdss"
echo "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84  $sdss" | sha256sum -c -
uv run --locked --offline --no-sync python -B "$O/replay.py" "$sdss" "$run"
```

Use `--prepare-only` on the last command to run the correctness steps
without timing. Each invocation expects a fresh destination. The [replay](replay.py)
installs the exact wheel into an isolated target, prepares and verifies
six files, reconstructs the expected columns and output file digests,
and compares the [stress probes](stress.py) and [dispatch checks](preflight.py).
The preparation path was tested in a new scratch directory. Full mode
then calls [the same measurement script](measure.sh) that produced the
archived records. CPU 2 must be available. The original run used the
individual stages. Elapsed times vary. All observations remain under
the destination. To inspect a completed timing run independently, use

```bash
uv run --locked --offline --no-sync python -B "$O/verify.py" --measurements "$run"
```

The verifier requires the frozen driver. If the working tree has
advanced, use a separate scratch copy of the repository with
[sources.tar.gz](sources.tar.gz) and [tests.tar.gz](tests.tar.gz)
extracted into its root. Retain the study directories. Never overwrite
a checkout with pending edits.

## Further semantic checks

These commands use the target created by the primary replay.

```bash
export PYTHONPATH="$run/wheel-install:$PWD" PYTHONHASHSEED=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv run --locked --offline --no-sync python -B "$O/sdss_table.py" "$sdss" > "$run/sdss-table.jsonl"
cmp "$run/sdss-table.jsonl" "$O/raw/sdss-table.jsonl"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider \
  tests/test_fits_text.py tests/test_native_buffers.py "$O/test_limits.py"
bash "$O/focus.sh" "$run"
bash "$O/upstream.sh" "$run"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked --offline --lib
```

The focus and upstream scripts also need CPUs 2 and 1 respectively.
The [full test invocation](complete.sh) records the original machine's
Kepler fixture and extra Lightkurve environment. They are separate
prerequisites for that larger suite. [Staged qualification](qualify.sh)
checked the native digest for MAD before freezing. [Build](dist.sh)
and [clean rebuild](rebuild.sh) show the release commands and fixed
scratch paths used here. The [result](raw/rebuild.json) compares all
61 installed package files, including the native module. Independent
toolchains may generate different binaries.

## Optional Fermi consumer study

Use the existing `work`, `run`, thread limits and `PYTHONPATH` from
above. The additional locked dependencies and [NASA file](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/14yr_catalog/)
need network access the first time.

```bash
consumers="$work/consumers"
mkdir "$consumers"
cp "$W/consumers.toml.txt" "$consumers/pyproject.toml"
cp "$W/consumers.lock.txt" "$consumers/uv.lock"
env -u PYTHONPATH uv sync --project "$consumers" --locked --python 3.12.16
file="$work/gll_psc_v35.fit"
curl --fail --location --proto '=https' \
  https://fermi.gsfc.nasa.gov/ssc/data/access/lat/14yr_catalog/gll_psc_v35.fit -o "$file"
echo "e3b3ea278412b7bda4c259ab558f00b76605be59eb84e44086a862a179ffc3e6  $file" | sha256sum -c -
taskset -c 2 "$consumers/.venv/bin/python" -B "$O/fermi.py" "$file" > "$run/fermi.jsonl"
cmp "$run/fermi.jsonl" "$O/raw/fermi.jsonl"
taskset -c 2 "$consumers/.venv/bin/python" -B "$O/products.py" "$file" "$run/products.jsonl"
uv run --locked --offline --no-sync python -B "$O/verify.py" --fermi "$run/products.jsonl"
```

The [full consumer probe](fermi.py) includes name lookups, auxiliary
tables and source positions. The [timing script](products.py) omits
the name lookups and compares per-call table fingerprints and, where
applicable, Cartesian positions. The default byte-table fingerprint
was recorded from the first reference call. The other two modes use
the previously recorded consumer and explicit Unicode references.
