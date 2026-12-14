# Reproduce the checks and timings

Work in a fresh extraction of the study archive, from its project root.
Use Linux x86-64, CPython 3.12.16, uv and Node. The wheel targets glibc
2.38 or newer. The exact dispatch gates depend on NumPy's CPU features
and FP configuration. The [original host](raw/environment.log) was a
three-vCPU KVM guest. Keep assertions enabled and leave
`RASTROPY_DISABLE_ACCELERATION` unset. Source builds use Rust and maturin.
Different library, compiler and CPU choices require new qualification.

## Verify the recorded run offline

The original detector and survey inputs are unnecessary here. Add
`--offline` to uv commands when using a populated cache.

```sh
set -eu
O=docs/benchmarks/development256
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra parquet --no-install-project
uv pip install --no-deps "$O"/*.whl
uv pip check
uv run --locked --no-sync python -B "$O/verify.py" > verified.json
cmp verified.json "$O/AUDIT.json"
uv run --locked --no-sync python -B "$O/finite.py" .venv > finite.json
cmp finite.json "$O/raw/finite.json"
uv run --locked --no-sync python -B "$O/stress.py" .venv > stress.json
cmp stress.json "$O/raw/stress.json"
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
uv run --locked --no-sync python -B -m pytest -q -p no:cacheprovider \
  "$O/test_verify.py" "$O/test_project_calls.py" tests/test_biweight_batch.py \
  tests/test_native_buffers.py tests/test_grouped*.py tests/test_robust.py
```

The [source manifest](source.json) and [test manifest](tests.json) bind the
copies in `sources.tar.gz` and `tests.tar.gz`. The auditor checks the wheel
payloads, sdist, original rebuild, release tests and all retained journals.
It reconstructs the exact analysis and rejects missing cases. The hashes
detect changes relative to the included manifests. They do not sign or
independently witness execution.

Use [dist.sh](dist.sh) and [rebuild.sh](rebuild.sh) as the original build
recipes. [Qualification](qualify.sh), [full suite](complete.sh),
[focused suite](focus.sh), [external consumer](consumer.sh), [public
calls](surface.sh) and [upstream](upstream.sh) preserve the commands used.
Some assume cached optional environments and observations at absolute
paths on the recording host. Those data and third-party distributions
are outside the archive. The offline audit checks those results without
rerunning the original external environments. Building a different wheel
can change hashes embedded in qualification checks.

## Prepare local benchmark data

Use a clean output directory and the same environment as above. Each
launcher checks the complete input digest before starting its clock.
For a single case only the corresponding input is required.

```sh
D=benchmark-results/workflow256
B=benchmark-results/inputs
mkdir -p "$D" "$B/lfc227"
uv pip install --no-deps --target "$D/wheel-install" "$O"/*.whl
uv pip install --no-deps --target "$D/photutils" photutils==3.1.1

curl --fail --location --proto '=https' \
  'https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet' \
  -o "$B/ztf-dr24-npix558.parquet"
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $B/ztf-dr24-npix558.parquet" | sha256sum -c

curl --fail --location --proto '=https' \
  'https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content' \
  -o "$B/lfc.tar.bz2"
echo "373cfadcbfa4172516c146c8d07b0485e77f73a7af02712d71fc775e33fce659  $B/lfc.tar.bz2" | sha256sum -c
tar -xOjf "$B/lfc.tar.bz2" example-cryo-LFC/ccd.037.0.fits > "$B/lfc227/ccd.037.0.fits"
echo "5d0e92f0c6a5749e2a264129d1821d29f8941b09adb36ce11a8e7cf5067296c3  $B/lfc227/ccd.037.0.fits" | sha256sum -c
```

See [IRSA DR24](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
and [Tollerud and Craig](https://doi.org/10.5281/zenodo.3254683) for data provenance.
Do not overwrite matching inputs or archived results when repeating a run.

## Measure

Run with exclusive access to CPU 1, enough free RAM for the largest
process, and no concurrent tests. The full control matrix can take
well over an hour. The quick example uses just one task and size.

```sh
uv run --locked --no-sync python -B "$O/measure.py" "$D/check" --gates --case tiles-medium
uv run --locked --no-sync python -B "$O/measure.py" "$D/timed" --case tiles-medium
```

Repeat with `catalog`, `tiles` or `map` followed by `-medium`, `-large` or
`-super` and a fresh destination. The full run omits the case switch.

```sh
uv run --locked --no-sync python -B "$O/measure.py" "$D/admission" --gates
uv run --locked --no-sync python -B "$O/measure.py" "$D/replay"
uv run --locked --no-sync python -B "$O/verify.py" --folder "$D/replay" > "$D/audit.json"
```

The admission pass adds dispatch and independent sample checks. Measurement
validates each worker against the retained stock answer before starting
the next one. Each invocation creates a new destination and aborts on
failure. The [protocol](design.md) specifies the estimands and uncertainty.
The [analysis](verify.py) and [launcher](measure.py) consume the existing
frozen plan. `prepare_plan.py` is an original recording step. Never use
it to rewrite an existing plan.
