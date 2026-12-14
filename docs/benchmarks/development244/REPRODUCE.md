# Reproduce the Palomar clipping and combination study

Use Bash from the repository root with Linux x86-64, glibc 2.38 or later,
CPython 3.12.16, Rust and uv. The experiment used one process pinned to
logical CPU 2 on an 8 GB host. Some verification commands use CPU 0 or 1.
Node runs the interaction checks. Assertions must be enabled.

## Audit the stored results

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development244"
work=$(mktemp -d)
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
sha256sum --check --quiet "$O/raw/plan.sha256"
unset PYTHONPATH RASTROPY_DISABLE_ACCELERATION
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv sync --locked --extra benchmark-data --python 3.12.16 \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked -j 1'
uv run --locked --offline --no-sync python -B "$O/verify.py" > "$work/audit.json"
cmp "$O/AUDIT.json" "$work/audit.json"
uv run --locked --offline --no-sync python -B "$O/check_calibration.py" > "$work/products.json"
cmp "$O/raw/calibration.json" "$work/products.json"
python -B -S "$O/recurrence.py" > "$work/recurrence.json"
cmp "$O/raw/recurrence.json" "$work/recurrence.json"
uv run --locked --offline --no-sync python -B -m pytest -q -p no:cacheprovider \
  "$O/test_verify.py" "$O/test_replay.py" "$O/test_sensitivity.py"
python -B -S "$O/sensitivity.py" > "$work/exact.json"
cmp "$O/raw/sensitivity.json" "$work/exact.json"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B \
  "$O/proof.py" > "$work/solver.json"
cmp "$O/raw/proof.json" "$work/solver.json"
python -B -S "$O/metrics.py" --check
python -B -S "$O/check_chart.py"
```

The [verifier](verify.py) rechecks the archive and estimates from the
raw rows. Append `--require-clean` to its normal invocation to additionally
require zero errors and failures in the recorded complete package suite.
The [calibration check](check_calibration.py) is separate. Checksums
establish consistency with trusted archived payloads. They do not
authenticate the host or independently prove the observations genuine.

## Repeat on the same data

The [file manifest](../development236/inputs.json) and
[archive reader](../development236/inputs.py) verify the download by
Tollerud and Craig ([Zenodo](https://doi.org/10.5281/zenodo.3254683),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Skip the
download and unpack steps if these fourteen files already exist.

```bash
C="$work/consumer"
mkdir "$C"
cp "$O/consumer.toml.txt" "$C/pyproject.toml"
cp "$O/consumer.lock.txt" "$C/uv.lock"
uv sync --locked --project "$C" --python 3.12.16
curl --fail --location --proto '=https' \
  https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content \
  --output "$work/lfc.tar.bz2"
python -B -S docs/benchmarks/development236/inputs.py "$work/lfc.tar.bz2"
F="$PWD/benchmark-results/inputs/lfc227"
D="$work/repeat"
uv run --offline --locked --no-sync python -B "$O/replay.py" "$F" "$C" "$D"
```

Use an empty destination name and an otherwise idle host. Allow at least thirty
minutes. Add `--prepare-only` to [check the prerequisites](raw/replay-check.log)
without measuring. The [launcher](replay.py) checks both consumer files,
installs the archived wheel without dependencies into a new directory,
and runs [the independent oracle](oracle.py). For a full replay it starts
three fresh [workers](experiment.py) in sequence. First it runs the
unmodified reference without Rastropy on its path. It then runs the
instrumented comparisons. The measurement process checks both journals
before taking any samples. The original study ran the same three
[commands](run.sh) separately. Fresh results are written to
`$D/estimates.json` and `$D/timings.html`. Preserve failures, including
the incomplete journal, and use a new destination for a new run.

## Additional checks on the installed binary

These commands work after either preparation or a full replay.

```bash
bash "$O/calibration.sh" "$F" "$D" "$C"
uv run --offline --locked --no-sync python -B "$O/check_calibration.py" "$D" > "$work/extra.json"
cmp "$O/raw/calibration.json" "$work/extra.json"
env PYTHONPATH="$D/wheel-install" uv run --offline --locked --no-sync python -B \
  "$O/sweep.py" "$D/wheel-install" > "$work/grid.json"
cmp "$O/raw/sweep.json" "$work/grid.json"
env PYTHONPATH="$D/wheel-install" uv run --offline --locked --no-sync python -B \
  "$O/clip_grid.py" "$D/wheel-install" > "$work/clip.json"
cmp "$O/raw/clip_grid.json" "$work/clip.json"
env PYTHONPATH="$D/wheel-install" PYTHONHASHSEED=0 NUMEXPR_NUM_THREADS=1 \
  RAYON_NUM_THREADS=1 taskset -c 2 uv run --offline --locked --no-sync \
  --project "$C" python -B "$O/profile_after.py" "$F" "$D/wheel-install" \
  > "$work/profile.log"
uv run --locked --no-sync --project "$C" --with pytest==9.2.0 python -B -c 'import pytest'
bash "$O/consumer.sh" "$D" "$C"
bash "$O/upstream.sh" "$D" "$C"
bash "$O/focus.sh" "$D"
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked --lib
```

The [build](dist.sh), [source rebuild](rebuild.sh), [qualification](qualify.sh)
and [complete suite](complete.sh) scripts preserve the original workspace
paths. Run adapted copies in a separate directory to avoid replacing
existing evidence. The complete suite adds Lightkurve and Kepler data
from [the earlier study](../development239/REPRODUCE.md). It can skip
the two optional CCDProc modules when CCDProc is absent. The consumer command
runs those tests explicitly. The [digest addition](pin.py) for the separate
MAD path followed a 960-test check of a staged copy. Other binary builds
need independent validation for that path.

### Recurrent names from ten public source releases

Use the [extended environment](../development237/REPRODUCE.md) for
the pandas and Matplotlib examples. Pass its `site-packages` path as
`EXTRAS`. This check reads the existing static survey and tests the
current wheel in a fresh Python process for each suite.

```bash
bash "$O/surface.sh" "$D" "$D/wheel-install" "$EXTRAS"
cmp "$O/raw/extended.json" "$D/extended.json"
```

The [audit](recurrence.py) checks the saved XML records against the
complete recurrent subset. It requires one successful automatic and one
successful reference-mode comparison per name. The public-code check
is separate from the timing plan and does not allocate workflow votes.
