# Verify and repeat the CCD measurements

Use Bash in the repository root or extracted `rastropy-study251` directory.
The measured build uses Linux x86-64 with glibc 2.38 or later, CPython
3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Use uv and keep Python assertions
enabled. The chart checks need Node. Use a fresh virtual environment.
Initial setup and fetching Z3 may need network access.

## Check the archive without telescope data

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development251"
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
cmp "$work/audit.json" "$O/AUDIT.json"
"${py[@]}" "$O/detector.py" > "$work/detector.json"
cmp "$work/detector.json" "$O/raw/detector.json"
python -BS "$O/recurrence.py" > "$work/recurrence.json"
cmp "$work/recurrence.json" "$O/raw/recurrence.json"
uv run --locked --no-sync --with z3-solver==4.15.4.0 \
  python -B "$O/proof.py" > "$work/proof.json"
cmp "$work/proof.json" "$O/raw/proof.json"
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
"${py[@]}" -m pytest -q -p no:cacheprovider "$O/test_verify.py" \
  tests/test_ccd_prepare.py tests/test_fits_owned.py tests/test_fits_image.py \
  tests/test_fits_text.py tests/test_interpolate.py tests/test_*convolution*.py \
  tests/test_native_buffers.py tests/test_routes_reload.py tests/test_imports.py
```

[The verifier](verify.py) reads each journal, confirms the schedule
and expected scientific results, compares the wheel and source
snapshots, checks test results and recomputes medians and intervals.
The [version before sealing](raw/before-measure.py.txt) differs only
by insertion of the plan digest. An independent table check recomputes
durations and ratios. The Node test exercises all eleven views using
a minimal DOM. The solver workload can take several minutes. A timeout
or unknown result is a failed check. Machine and package identity
matter. Checksums establish consistency with the supplied snapshots.

## Repeat on the observations

Keep the shell variables above. Use an otherwise idle host with CPU 2
available to `taskset` and sufficient memory. The original machine had
about 8 GiB of RAM in total. These jobs include several hundred image
operations and can take tens of minutes. Use local storage. Download
[Tollerud and Craig's LFC data](https://doi.org/10.5281/zenodo.3254683)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) or reuse
the fourteen matching files. The images are separate from the archive.

```bash
curl --fail --location --proto '=https' \
  https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content \
  --output "$work/lfc.tar.bz2"
python -BS "$O/inputs.py" "$work/lfc.tar.bz2"
F="$PWD/benchmark-results/inputs/lfc227"
bash "$O/replay.sh" "$F" "$work/new-run"
```

[The extractor](inputs.py) requires the exact archive SHA-256 and checks
every selected FITS file. The [launcher](replay.sh) uses a new directory
and independent wheel installation. It reconstructs expected outputs
from raw bytes, runs the stock-only workers, checks the installed-wheel
outputs and dispatch, then repeats the image and batch comparisons.
Find the fresh results in `new-run/METRICS.md`, `new-run/timings.html`
and `new-run/AUDIT.json`. Speeds vary. The audit distinguishes original
release evidence from fresh measurements. The replay does not generate
new test or proof logs for the historical release. Run the checks in
the first section independently.

## Historical build records

[The build](dist.sh) and [independent rebuild](rebuild.sh) require a
locked Rust toolchain environment and populated Cargo cache. The
[source](source.json) and [test](tests.json) manifests identify
the frozen files. The package comparison covers all wheel files under
`rastropy/`. ZIP timestamps and distribution metadata may differ. The
[qualification](qualify.sh) ran before adding the measured native hash
to the existing MAD allowlist. The measured source already contains
that digest. Do not run [pin insertion](pin.py) twice.

[The full suite](complete.sh) used an auxiliary Lightkurve environment
and local Kepler data. [CCDProc tests](consumer.sh) and some [public-call
checks](surface.sh) used additional local environments. These scripts
identify historical host paths. The verification and timing instructions
above need none of those paths. A different native build may delegate
additional inputs.
