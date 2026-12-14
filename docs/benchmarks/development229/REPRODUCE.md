# Replaying the measurements

Run these commands from the project root in Bash with assertions enabled.
The measurements used CPython 3.12 on GNU/Linux x86-64, uv 0.13.13,
Rust 1.100.1 and the repository lock. Use a trusted checkout. Binary
identity checks apply to the archived build. Different platforms and
compiler outputs require a fresh qualification.

## Audit with no data download

Use the repository development environment with its locked dependencies.
The commands below need the existing environment and Node.js for the
chart check. The first command checks files relative to a trusted manifest.
The next commands independently recompute statistics, reference values
and complete timing schedules and exercise damaged-record cases.

```bash
O=docs/benchmarks/development229
(cd "$O" && sha256sum -c SHA256SUMS)
uv run --locked --offline --no-sync python -B "$O/verify.py"
uv run --locked --offline --no-sync python -B -m pytest -p no:cacheprovider -q "$O/test_verify.py"
python -B -S "$O/metrics.py"
python -B -S "$O/survey_report.py"
python -B -S "$O/check_chart.py"
```

[verify.py](verify.py) reads archived clocks, inputs and XML, and
loads the [earlier verification helpers](../development228/verify.py) by
checked digest to inspect the shared [reference arrays](../development228/raw/gate01/arrays).
It calls ERFA independently for all 18 component workloads. It does not
import Rastropy or the performance drivers. Timed results were hashed
as they ran. A digest cannot establish a measurement's authenticity on
an untrusted host. There is no independent signature.

## Fresh SunPy profile

Download the official SDO/AIA sample once. The script verifies its
SHA-256 before use. No data downloads occur during the measurement.
The included wheel is specific to CPython 3.12 on x86-64 glibc 2.38+.
Use a machine with CPUs 1 and 2 available and enough memory for both
map reprojections and the largest case. Use a fresh output path for each
run. The retained versions use the same project and lock as the
[earlier study](../development228/project.toml.txt).

```bash
O=docs/benchmarks/development229
work=$(mktemp -d)
curl -fL https://media.githubusercontent.com/media/sunpy/data/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/AIA20110607_063302_0171_lowres.fits -o "$work/aia.fits"
bash "$O/replay.sh" "$work/run" "$work/aia.fits" all
```

Choose `gate` for only the three exact preflight runs, `measure` for
preflight and 12 workflow rounds, or `components` for preflight, live
call capture, differential setup checks and the full scale matrix.
The default `all` runs both studies. A failure stops the run, preserving
partial logs. [read_run.py](read_run.py) validates the result and prints
new estimates to the run's summary.json. Runtime and process peaks will
vary. The run never substitutes reference timings for new results.

## Component-only run from the captured arrays

This needs the main locked environment and CPU 1. NumPy reads the
stored arrays with pickle disabled. The output directory can be removed
after inspection.

```bash
O=docs/benchmarks/development229
work=$(mktemp -d)
uv pip install --no-deps --target "$work/pkg" "$O"/*.whl
mkdir "$work/inputs"
cp "$O/raw/shadow01/inputs.json" "$work/"
uv run --locked --offline --no-sync python -B - "$O" "$work" <<'PY'
import numpy as np
from pathlib import Path
import sys
study, root = map(Path, sys.argv[1:])
with np.load(study / "raw/solar-inputs.npz", allow_pickle=False) as arrays:
    for name in arrays.files:
        assert len(name) == 64 and int(name, 16) >= 0
        np.save(root / "inputs" / (name + ".npy"), arrays[name], allow_pickle=False)
PY
(
export PYTHONPATH="$work/pkg" PYTHONHASHSEED=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
taskset -c 1 uv run --locked --offline --no-sync python -B -W error "$O/scales.py" "$work" "$work/samples.jsonl"
taskset -c 1 uv run --locked --offline --no-sync python -B - "$O" "$work" <<'PY'
import sys
from pathlib import Path
study, root = map(Path, sys.argv[1:])
sys.path.insert(0, str(study))
import verify
with verify.np.load(study / "raw/solar-inputs.npz", allow_pickle=False) as inputs:
    print(verify.scales(verify.journal(root / "samples.jsonl"), inputs))
PY
)
```

## Source survey and validation history

```bash
O=docs/benchmarks/development229
work=$(mktemp -d)
PYTHONPATH="$PWD" uv run --locked --no-sync python -B -S "$O/packages.py" "$work/src" "$work/calls.json"
cmp "$work/calls.json" "$O/raw/calls.json"
```

The scanner contacts only the recorded PyPI file host with the release
index present. It can also use previously downloaded archives. Parsing
third-party docstrings may raise SyntaxWarning. Those files are data,
never imported by the scanner. [survey.sh](survey.sh) and
[extra.sh](extra.sh) retain the local resolution and consumer-test commands.

The [package source](sources.tar.gz) and [test inputs](tests.tar.gz)
are frozen separately. [dist.sh](dist.sh), [rebuild.sh](rebuild.sh),
[complete.sh](complete.sh) and [isolated.sh](isolated.sh) are the
historical local commands. They assume the original workspace, a locked
Lightkurve dependency directory, Kepler sample and output paths.
Use a separate scratch checkout to recreate build artifacts. The sdist
rebuild matched all 58 package files. Wheel container metadata may differ.
[pin.py](pin.py) and [qualify.sh](qualify.sh) document the prior binary
allowlist update and are only applicable before that update.
The [test record](PROOF.md) preserves both full-suite failures.
