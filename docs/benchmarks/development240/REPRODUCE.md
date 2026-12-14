# Repeat the photon arrival experiment

Use Bash at the repository root. The measurements used x86-64 Linux,
CPython 3.12.16, uv 0.13.13, Rust 1.100.1 and CPUs 0 through 2.
The wheel targets manylinux 2.38. Keep assertions enabled. Use a clean
checkout with the neighboring development238 and development239 archives.
Python package synchronization and fetching the data require an initial
network connection. No data download is needed to audit the stored run.

## Audit and numerical checks

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development240"
W="$PWD/docs/benchmarks/development239"
P="$PWD/docs/benchmarks/development231"
work=$(mktemp -d)
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --offline --no-sync python -B "$O/verify.py" --require-clean > "$work/audit.json"
cmp "$O/AUDIT.json" "$work/audit.json"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/proof.json"
cmp "$O/raw/proof.json" "$work/proof.json"
uv pip install --offline --no-deps --target "$work/wheel-install" "$O/"*.whl
export OPENBLAS_NUM_THREADS=1
unset RASTROPY_DISABLE_ACCELERATION
env PYTHONPATH="$work/wheel-install" uv run --offline --locked --no-sync \
  python -B "$O/sweep.py" > "$work/sweep.json"
cmp "$O/raw/sweep.json" "$work/sweep.json"
env PYTHONPATH="$work/wheel-install" uv run --locked --offline --no-sync \
  python -B -m pytest -q -p no:cacheprovider "$O/test_formats.py"
bash "$O/focus.sh" "$work"
bash "$O/upstream.sh" "$work"
uv run --locked --no-sync --with h5py==3.16.0 --with pytz==2026.6 python -B -c 'import h5py, pytz'
bash "$O/extra.sh" "$work"
python -B -S "$O/check_chart.py"
```

The [verifier](verify.py) checks the locked plan, reader, wheel payloads,
source and test snapshots, sdist, recorded rebuild, raw observations,
project and upstream test reports, job identities, role order, round numbers,
timings and the recomputed estimates. The two wheels have the same
development version. Their SHA-256 digests identify the actual artifacts.
The archive checks require trusted copies of the digests. They do not
establish provenance against someone who can replace the entire repository.
The final display check uses Node and a minimal DOM to exercise 36 views.
`--require-clean` refers to the installed project suite. The independent
private format comparison retains its [40 differences](PROOF.md#format-identity).

## Fresh timings on public data

Keep the same shell. The [profile](../development231/consumers.toml.txt)
includes Gammapy 2.2. The [runner](run.py) installs each wheel into a
different temporary directory. The stock reference process starts with
neither installed. The two timed controls run outside all scopes in their
respective wheel processes.

```bash
mkdir "$work/profile" "$work/inputs" "$work/run"
cp "$P/consumers.toml.txt" "$work/profile/pyproject.toml"
cp "$P/consumers.lock.txt" "$work/profile/uv.lock"
env -u VIRTUAL_ENV -u PYTHONPATH -u UV_PROJECT_ENVIRONMENT \
  uv sync --project "$work/profile" --locked --python 3.12.16
curl --fail --location --proto '=https' \
  https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits \
  -o "$work/inputs/events.fits"
echo "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0  $work/inputs/events.fits" | sha256sum -c
uv run --locked --offline --no-sync python -B "$W/oracle.py" "$work/inputs" > "$work/oracle.json"
cmp "$O/raw/oracle.json" "$work/oracle.json"
bash "$O/reference.sh" "$work/profile" "$work/inputs" "$work/run/reference.jsonl"
bash "$O/run.sh" "$work/profile" "$work/inputs" "$work/run" gate
bash "$O/run.sh" "$work/profile" "$work/inputs" "$work/run" measure
uv run --locked --offline --no-sync python -B "$O/verify.py" --replay "$work/run" > "$work/fresh.json"
```

Collect a fresh run in a new directory each time. The scripts use
exclusive file creation and do not retry. Keep competing jobs off the
machine. The measurement expects CPU 2 to be available. A change to the
core or environment requires an explicitly labeled variant and matching
identity checks. Replaying the science requires the same input and output
digests. Times and the resulting intervals will vary.

## H.E.S.S. reader

The input manifest is [archived separately](../development225/raw/hess.json).
The script reads four files under
`docs/data-discovery/gammapy-input146/data/hess-dl3-dr1/data` and checks
their digests. With those fixtures in place run the following commands.

```bash
env PYTHONPATH="$work/wheel-install:$PWD" PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 \
  taskset -c 2 uv run --offline --locked --no-sync --project "$work/profile" \
  python -B "$O/hess.py" "$work/wheel-install" > "$work/hess.json"
cmp "$O/raw/hess.json" "$work/hess.json"
```

## Development build and broader suite

The packaged [sources](sources.tar.gz) and [tests](tests.tar.gz) are
frozen independently. [Distribution build](dist.sh), [rebuild](rebuild.sh),
[qualification](qualify.sh), [full project run](complete.sh),
[public name check](../development239/surface.sh) and [control](control.sh)
scripts record the original workspace paths. These are provenance records.
For a separate build, use a disposable checkout with the pinned Rust
toolchain, a synchronized environment, the Kepler file and the optional
Lightkurve profile described in the [prior study](../development239/REPRODUCE.md).
Substitute local scratch paths in copies of the commands. Avoid overwriting
the archive. The new native hash was admitted to the existing MAD route
only after the [960-case qualification](raw/qualify.log). A different
compiler or binary can legitimately produce a different hash and require
separate qualification.
