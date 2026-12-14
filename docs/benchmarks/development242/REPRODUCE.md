# Replay the CCD stack benchmark

Use Bash in the repository root on Linux x86-64 with Python 3.12.16,
glibc 2.38 or later, uv, and CPU 2 available. The original machine had
about 8 GB of RAM. CPU 0 is used for separate test commands. Keep
assertions enabled. The wheel is a development artifact. The [manifest](source.json)
and [audit](AUDIT.json) identify its exact source and binary.

## Audit without measuring

This uses the archived study directories, including the file inventory
under development236 and previous source list under development241.
The first environment preparation may need network access and Rust.
Node is required for the interaction check.

```bash
set -euo pipefail
O=$PWD/docs/benchmarks/development242
work=$(mktemp -d)
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet -c "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked -j 1'
unset RASTROPY_DISABLE_ACCELERATION
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
uv run --locked --offline --no-sync python -B "$O/verify.py" > "$work/checked.json"
cmp "$O/AUDIT.json" "$work/checked.json"
uv run --locked --offline --no-sync python -B -m pytest -q \
  -p no:cacheprovider "$O/test_verify.py" "$O/test_replay.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B \
  "$O/proof.py" > "$work/proof.json"
cmp "$O/raw/proof.json" "$work/proof.json"
python -B -S "$O/ambient_check.py" > "$work/ambient.json"
cmp "$O/raw/state.json" "$work/ambient.json"
python -B -S "$O/guard_check.py" > "$work/phases-check.json"
cmp "$O/raw/phases-check.json" "$work/phases-check.json"
python -B -S "$O/metrics.py" --check
python -B -S "$O/check_chart.py"
```

The audit checks the archived observations and estimates. Use
`verify.py --require-clean` to also require the complete suite to pass.
That strict command rejects this archive because of the
[recorded failures](PROOF.md#time-series-state). A successful journal
audit alone does not qualify a release. Trust in the archived source,
hashes and host is assumed.

## New measurement

Prepare the locked consumer environment and the
[original LFC images by Tollerud and Craig](https://doi.org/10.5281/zenodo.3254683)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [reader](../development236/inputs.py) validates the archive and
unpacks only fourteen listed files. This benchmark uses the first six.
If the images are already present, skip downloading and unpacking.

```bash
C="$work/consumer"
mkdir "$C"
cp "$O/consumer.toml.txt" "$C/pyproject.toml"
cp "$O/consumer.lock.txt" "$C/uv.lock"
uv sync --locked --python 3.12.16 --project "$C"
curl --fail --location --proto '=https' \
  https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content \
  --output "$work/lfc.tar.bz2"
python -B -S docs/benchmarks/development236/inputs.py "$work/lfc.tar.bz2"
F="$PWD/benchmark-results/inputs/lfc227"
uv run --offline --locked --no-sync python -B "$O/replay.py" "$F" "$C" "$work/repeat"
```

Append `--prepare-only` for the [short check](raw/replay-check.log).
The [launcher](replay.py) creates a new directory, verifies the consumer
profile, installs the saved wheel and compares the independent image
calculations. A full run calls [the three workers](run.sh) in order
and writes `estimates.json` and `timings.html` for that run. The original
study launched each worker separately. The launcher has its own
[coordination tests](test_replay.py). The timing phase checks the
reference and gate again before beginning. Use a new destination for
each attempt. Leave the host idle for the duration, which can take tens
of minutes. For another environment, adapt a separate study copy with
its own identities, affinity and measurements.

## Additional wheel tests

```bash
install="$work/wheel-install"
uv pip install --offline --no-deps --target "$install" "$O/"*.whl
env PYTHONPATH="$install" PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 taskset -c 2 \
  uv run --offline --locked --no-sync --project "$C" python -B \
  "$O/profile_after.py" "$F" "$install" > "$work/profile.log"
env PYTHONPATH="$install" uv run --offline --locked --no-sync python -B \
  "$O/stress.py" "$install" > "$work/stress.json"
cmp "$O/raw/stress.json" "$work/stress.json"
bash "$O/focus.sh" "$work"
bash "$O/upstream.sh" "$work" "$C"
env PYTHONPATH="$install:$PWD/tests" PYTHONHASHSEED=0 taskset -c 0 \
  uv run --offline --locked --no-sync python -B "$O/ambient.py" "$install" \
  > "$work/ambient242.json"
env PYTHONPATH="$install:$PWD/tests" PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 \
  MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 \
  taskset -c 0 uv run --offline --locked --no-sync python -B \
  "$O/guard_phases.py" "$install" > "$work/phases.json"
```

Cache `pytest==9.2.0` in the consumer environment first if the upstream
test command needs it. Repeat `ambient.py` with the earlier
development241 wheel in another target directory for the comparison.
Independent diagnostic counts can vary.

The [build](dist.sh), [rebuild](rebuild.sh) and [complete tests](complete.sh)
record workspace-specific paths. The full suite also uses the optional
Lightkurve environment and Kepler input described in
[development239](../development239/REPRODUCE.md). Run adapted copies in a
scratch checkout to avoid overwriting evidence. The unrelated standalone
MAD implementation has an ABI allowlist. Only after testing a [staged
copy](qualify.sh) was [the new binary hash](pin.py) added. Other binary
hashes require their own validation.
