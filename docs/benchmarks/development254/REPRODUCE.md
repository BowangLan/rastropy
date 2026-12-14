# Reproduce the observer study

Run from a checkout or the extracted `rastropy-study254` directory with
Bash, uv, Node, Linux x86-64, glibc 2.38 or later and Python assertions
enabled. The locked profile uses CPython 3.12.16, Astropy 7.2.4, PyERFA
2.0.1.5, NumPy 2.5.5 and PyArrow 23.0.0. First installation and loading
Z3 may require network access.

## Offline audit once dependencies are installed

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development254"
work=$(mktemp -d)
export UV_PROJECT_ENVIRONMENT="$work/venv"
unset PYTHONPATH RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra parquet --no-install-project
uv pip install --python "$work/venv/bin/python" --offline --no-deps "$O"/*.whl
uv pip check --python "$work/venv/bin/python"
py=(uv run --locked --offline --no-sync python -B)
"${py[@]}" "$O/verify.py" > "$work/audit.json"
cmp "$O/AUDIT.json" "$work/audit.json"
"${py[@]}" "$O/evidence.py" > "$work/extra.json"
cmp "$O/raw/extra.json" "$work/extra.json"
"${py[@]}" "$O/recurrence.py" > "$work/recurrence.json"
cmp "$O/raw/recurrence.json" "$work/recurrence.json"
"${py[@]}" "$O/transfer.py" > "$work/transfer.json"
cmp "$O/raw/transfer.json" "$work/transfer.json"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/proof.json"
cmp "$O/raw/proof.json" "$work/proof.json"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/rounding.py" > "$work/rounding.json"
cmp "$O/raw/rounding.json" "$work/rounding.json"
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
"${py[@]}" -m pytest -q -p no:cacheprovider "$O/test_verify.py" "$O/test_sky.py" "$O/test_project_calls.py" tests/test_observer_time.py tests/test_mjd_batch.py tests/test_exposure_time.py tests/test_time_scales.py tests/test_native_buffers.py
"${py[@]}" "$O/stress.py" "$work/venv" > "$work/stress.json"
cmp "$O/raw/stress.json" "$work/stress.json"
```

The audit verifies the archived source, test identities, package
payloads, validation outcomes, method, trial records, digests, dispatch
evidence and reported statistics. It preserves failures. The strict
suite check in [the report](REPORT.md) separately enforces a fully
passing integration suite including isolated guard checks. Checksums bind artifacts to these files.
They provide no external signature or protection against replacing
the entire archive. The Node check uses a small DOM and exercises
33 chart views. It does not check pixels.

## Complete timed replay with public data

Keep the environment above. Fetch two Parquet files and one FITS
file, about 702 MB total. No service credentials are needed. The
[download helper](inputs.py) checks whole-file SHA-256 digests.
Keep the directory outside the archived evidence. The recorded run
requires CPU 2 in the process affinity mask. Use an idle machine and
allow time for 22 full stock conversions for each sample, plus the
other treatments and validation. The follow-up angle calculation is included
in each trial. Allow several hours on one core.

```bash
"${py[@]}" "$O/inputs.py" "$work/data"
bash "$O/replay.sh" "$work/data" "$work/measurement"
```

A fresh directory holds journals, audit and tables. A failed or
interrupted run leaves the incomplete files for inspection. Use a
different directory for a new study. The [design](design.md) fixes
the order, validation conditions, timing boundaries and comparison
rules. The [source](experiment.py) uses fresh Time objects and
reads the real input files for every treatment. `oracle.py` reads
Fermi's MET, RA and Dec fields directly from the known byte layout and uses a
different Parquet reading path. `verify.py` reconstructs the trial
schedule and checks identities without importing the benchmark driver.

The optional diagnostics below require CPU 0. The C control requires
a GNU-compatible x86-64 build environment. They include prior-wheel
comparisons and intentionally exercise volatile processor state.
Their observations can vary. The archived full test run also used
separate Lightkurve and CCDProc environments and a Kepler FITS file.
Those external environments and telescope files are outside the bundle.

```bash
STUDY_PROPERTY_CHECKS=1 bash "$O/upstream.sh" "$work/time-deterministic" "$work/venv"
bash "$O/control.sh" "$work/ambient"
```
