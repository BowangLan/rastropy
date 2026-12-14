# Reproduce the Hale FITS results

Use Bash in the repository root. The measured platform used Linux
x86-64, CPython 3.12.16, uv 0.13.13, Rust 1.100.1, Astropy 7.2.4 and
NumPy 2.5.5. The included wheel needs glibc 2.38 or newer.
The published paths assume logical CPUs 0–2 are available.
Leave Python assertions enabled. Initial environment setup can use
the network. The recorded trials ran offline.

## Check the evidence without the exposures

Keep [the CCDProc profile](../development227/ccdproc-project.toml.txt)
and its [lockfile](../development227/ccdproc-uv.lock.txt) in their
existing relative locations. These checks assume a trusted copy of
this study. File hashes detect accidental edits and do not establish
who created the measurements.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development236"
P="$PWD/docs/benchmarks/development227"
work=$(mktemp -d)
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
sha256sum --check --quiet "$O/raw/plan.sha256" "$O/raw/confirmation.sha256"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --offline --no-sync python -B "$O/verify.py" > "$work/audit.json"
cmp "$work/audit.json" "$O/AUDIT.json"
uv run --locked --offline --no-sync python -B "$O/confirm.py" \
  "$O/raw/confirmation.jsonl" > "$work/confirmed.json"
cmp "$work/confirmed.json" "$O/CONFIRMATION.json"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider "$O/test_verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/model.json"
cmp "$work/model.json" "$O/raw/proof.json"
python -B -S "$O/check_chart.py"
```

The last command uses Node to exercise all 24 plot interactions.
The verifier reads the source and test snapshots, wheel, source
distribution, clean rebuild manifest, test results and full journals.
It validates order, identity, timings, observed state, warnings and
warmup dispatch before recomputing the primary estimates. The independent
confirmation has its own verifier. The [design](design.md) and
[follow-up](confirmation.md) describe which trials belong to each run.

## Repeat the observations

Use the [Tollerud and Craig archive](https://doi.org/10.5281/zenodo.3254683)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [acquisition record](../development227/lfc-acquisition.json)
documents the original download. The archive is about 162 MB.
The extraction verifies the archive and fourteen complete files.
Existing images must match exactly.

```bash
mkdir "$work/consumer"
cp "$P/ccdproc-project.toml.txt" "$work/consumer/pyproject.toml"
cp "$P/ccdproc-uv.lock.txt" "$work/consumer/uv.lock"
uv sync --project "$work/consumer" --locked --python 3.12.16
curl --fail --location --output "$work/lfc.tar.bz2" \
  https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content
python -B -S "$O/inputs.py" "$work/lfc.tar.bz2"
inputs="$PWD/benchmark-results/inputs/lfc227"
uv run --locked --offline --no-sync python -B "$O/replay.py" \
  "$inputs" "$work/consumer" "$work/repeat"
bash "$O/confirm.sh" "$work/repeat" "$inputs" "$work/consumer"
uv run --locked --offline --no-sync python -B "$O/confirm.py" \
  "$work/repeat/confirmation.jsonl" > "$work/repeat/confirmed.json"
```

Choose a new output directory for each repeat. Add `--prepare-only`
to `replay.py` for the raw data check and two isolated comparisons
without timing. It installs the archived wheel under the output directory.
A full run produces `estimates.json` and raw JSON Lines journals. A
replay checks the exact driver and pinned profile hashes. Scheduling,
memory traffic and filesystem state will change performance.

## Check the installed wheel and source

```bash
bash "$O/focus.sh" "$work/repeat"
bash "$O/upstream.sh" "$work/repeat"
PYTHONPATH="$work/repeat/wheel-install" uv run --locked --offline --no-sync \
  python -B "$O/stress.py" "$work/repeat/wheel-install" > "$work/stress.json"
cmp "$work/stress.json" "$O/raw/stress.json"
export PYO3_PYTHON="$PWD/.venv/bin/python"
cargo test --locked --lib
cargo clippy --locked --all-targets -- -D warnings
```

The full local invocation [complete.sh](complete.sh) also uses a
pre-existing Lightkurve environment and original Kepler file at host
paths. To run the complete suite elsewhere, point those two paths
at equivalent dependencies and data. [downstream.sh](downstream.sh)
uses a `consumer` directory next to `wheel-install` and an offline
uv cache containing pytest 9.2.0. The archived
[build](dist.sh) and [clean rebuild](rebuild.sh) scripts assume an
empty build destination. Run those scripts in a scratch checkout.
The native hash in this distribution was admitted after a separate
[960-test run](raw/qualify.log). The staging scripts describe how that
pin was added to the previous source. It is already in this version.
