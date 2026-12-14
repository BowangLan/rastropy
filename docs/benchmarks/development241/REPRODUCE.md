# Replaying the ZTF scatter study

Use Bash at the root of a clean checkout with the development240 and
development241 archives. This experiment uses CPython 3.12.16 on
x86-64 Linux, Astropy 7.2.4, NumPy 2.5.5, PyArrow 23.0.0, uv 0.13.13
and Rust 1.100.1. The archived wheel targets manylinux 2.38. Keep
Python assertions enabled. The benchmark worker is pinned to CPU 2.
The focused and upstream tests use CPU 0. If those CPUs are unavailable,
adjust the affinity in a separate labeled version of the experiment
with corresponding changes to the recorded identities and validation.

## Verify the saved run

Initial synchronization needs the package cache or a network connection.
The saved measurement audit does not need a fresh data download.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development241"
work=$(mktemp -d)
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked -j 1'
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
unset RASTROPY_DISABLE_ACCELERATION
uv run --locked --offline --no-sync python -B "$O/verify.py" > "$work/audit.json"
cmp "$O/AUDIT.json" "$work/audit.json"
uv run --locked --offline --no-sync python -B -m pytest -q \
  -p no:cacheprovider "$O/test_verify.py" "$O/test_replay.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B \
  "$O/proof.py" > "$work/proof.json"
cmp "$O/raw/proof.json" "$work/proof.json"
python -B -S "$O/metrics.py" --check
python -B -S "$O/check_chart.py"
```

The [verifier](verify.py) authenticates the pre-timing plan, source and
test manifests, wheel, source distribution, recorded rebuild and journal
identities. It checks call order, trial counts, strict integer clocks,
nested timing boundaries, monotonic process high-water marks, original
callback bindings as reported by the worker, the dispatch counts in
warmups, exact scientific outputs, state observations and recomputed
statistics. The [negative controls](test_verify.py) exercise its failure
paths. The normal check verifies that the archived evidence accurately
records **one failure** in the full project suite. Add `--require-clean`
to enforce a passing project suite. That stricter command **fails** on
this archive. See the [state comparison](PROOF.md#exception-cleanup-state).
Digests are relative
to the trusted repository contents. The display check uses Node.

## Validate the wheel

The source and wheel can share the same version number. The [source
snapshot](source.json), native digest and wheel digest identify this
development build. A clean target directory keeps the compiled wheel
separate from any editable installation.

```bash
install="$work/wheel-install"
uv pip install --offline --no-deps --target "$install" "$O/"*.whl
echo "d64c57dda707489e43325f1e978ed9ee4c21a155675546cde2ff1af4ec88eb73  $(echo "$install"/rastropy/_native*.so)" | sha256sum -c
env PYTHONPATH="$install" uv run --offline --locked --no-sync python -B \
  "$O/stress.py" > "$work/stress.json"
cmp "$O/raw/stress.json" "$work/stress.json"
bash "$O/focus.sh" "$work"
bash "$O/upstream.sh" "$work"
```

The focused suite expects the same project test files. The upstream
tests select Astropy's group tests and MAD functions, once outside
and once inside the public scope.

To repeat the separate state diagnostics, install the archived development240
and development241 wheels into `benchmark-results/workflow240/wheel-install`
and `benchmark-results/workflow241/wheel-install` in a clean checkout. Run
`bash "$O/ambient.sh" "$PWD"/benchmark-results/workflow{240,241}/wheel-install`
and `bash "$O/cleanup.sh" "$work"`. The latter records 128 fixed samples per
wheel and keeps assertion failures in JSON. The locations and frequency of
intermittent differences may change between runs.

## Retrieve the data and perform a new comparison

The [IRSA notebook](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
describes the dataset. This file is about 247 MB. Reuse a local copy
with the identical digest if available. The study used a machine with
about 8 GB of RAM. Make sure other benchmarks and builds have finished
before running `measure`. Use a new output directory for each attempt.

```bash
path="$work/part0.snappy.parquet"
curl --fail --location --proto '=https' \
  'https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet' \
  -o "$path"
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $path" | sha256sum -c
```

### One-command replay

After synchronization and download, run the [launcher](replay.py) with
the locked environment. It installs the archived wheel in the destination,
verifies the data and independent calculation and runs the three phases.
Allow tens of minutes. A successful run writes `estimates.json` and a
standalone `timings.html` there. It never updates the published results.

```bash
uv run --offline --locked --no-sync python -B "$O/replay.py" "$work/new" --input "$path"
```

Append `--prepare-only` for a [short installation and data check](raw/quick.log).
Use a new directory for the next command. The [launcher tests](test_replay.py)
simulate success and injected failures with the retained journals.
The original measurements used the individual workers below.

### Manual replay

With `install` set to the directory from the wheel check, run the same
phases separately.

```bash
mkdir "$work/run"
uv run --offline --locked --no-sync python -B "$O/oracle.py" "$path" > "$work/oracle.json"
cmp "$O/raw/oracle.json" "$work/oracle.json"
bash "$O/run.sh" "$path" "$work/run" reference -
bash "$O/run.sh" "$path" "$work/run" gate "$install"
bash "$O/run.sh" "$path" "$work/run" measure "$install"
uv run --offline --locked --no-sync python -B "$O/verify.py" \
  --replay "$work/run" > "$work/fresh.json"
```

The first process imports only stock dependencies. The gate and the
measurement each start a fresh interpreter with the installed wheel.
All original calls must agree with the reference observations. The
equal-length algorithm has a narrower, scientific-output comparison.
The timings are expected to vary. Files use exclusive creation and a
failed attempt is retained. Download, process startup, imports and
result validation are outside the timed regions. The [file clock](design.md)
includes local Parquet access.

## Check the source-code sample

Use the [ten pinned source archives](../development229/releases.json)
from the [downstream survey](../development229/SURVEY.md). Run
`uv run --locked --offline --no-sync python -B -S "$O/incidence.py" DIR`
with their directory in place of `DIR`. Compare stdout with the saved
[call locations](raw/incidence.json). On the recorded Python version,
five invalid-escape warnings in lenstronomy go to stderr.
The script verifies digests and parses regular Python files without
importing the packages. It skips test files and directories named
`tests`, `test`, `docs`, `examples` or `benchmarks`. This broad spelling
scan and the earlier survey use different file and name filters.

## Build provenance

[Development build log](raw/build.log) · [Native tests](raw/rust.log) ·
[Qualification](qualify.sh) · [Distribution build](dist.sh) ·
[Rebuild](rebuild.sh) · [Complete suite](complete.sh).

These scripts retain workspace-specific paths, including a Kepler
fixture and the Lightkurve profile described in the
[previous table study](../development239/REPRODUCE.md). Run adapted
copies in a disposable checkout when rebuilding, to keep archived
artifacts unchanged. The unrelated standalone MAD path has a binary
allowlist. Its 960 tests ran against a staged copy before [the new
native identity](pin.py) was added to that allowlist. The frozen source
already has that identity. A new compiler output with a different digest
does not inherit those numerical qualifications.
