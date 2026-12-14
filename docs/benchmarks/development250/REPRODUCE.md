# Verify or repeat the Palomar study

Run Bash at the project root or in the extracted `rastropy-study250` directory.
Use Linux x86-64, glibc 2.38 or later, uv, Node, Python with assertions
enabled and the locked dependencies. The supplied binary targets CPython
3.12. The image workers use CPU 2, one thread per numerical library and
CPython 3.12.16. Affinity and the exact reference implementation are
checked. Keep other workloads off the machine during measurement.

## Check the supplied evidence

The initial synchronization and installing Z3 may need internet access.
The commands create a separate environment with the measured wheel.
The data archive and SImMER are optional for this section.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development250"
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
"${py[@]}" "$O/verify.py" --cube
uv run --locked --no-sync --with z3-solver==4.15.4.0 \
  python -B "$O/proof.py" > "$work/proof.json"
cmp "$work/proof.json" "$O/raw/proof.json"
"${py[@]}" "$O/finite.py" > "$work/finite.json"
cmp "$work/finite.json" "$O/raw/finite.json"
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
python -BS "$O/recurrence.py" > "$work/recurrence.json"
cmp "$work/recurrence.json" "$O/raw/recurrence.json"
"${py[@]}" -m pytest -q -p no:cacheprovider "$O/test_verify.py" \
  tests/test_interpolate.py tests/test_*convolution*.py tests/test_native_buffers.py \
  tests/test_routes_reload.py tests/test_imports.py
```

[The verifier](verify.py) checks the original worker journals, package
contents, file digests, invocation order, dispatch, science outputs,
test counts and timing analysis. The version before the plan hash was
inserted is saved [here](raw/before-measure.py.txt). The chart test
exercises six views in a minimal DOM in Node. File hashes can detect
inconsistent evidence. They cannot independently authenticate the
execution or establish correctness on untested data.

## Get the public inputs

Download [Tollerud and Craig's LFC images](https://doi.org/10.5281/zenodo.3254683)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) or reuse the
same fourteen verified files. [The extractor](inputs.py) checks the archive
hash and every target file. [The SImMER wheel](https://pypi.org/project/simmer/1.1.1/)
is used as source for selected definitions. The original pandas environment
is outside this comparison. Neither download is bundled.

```bash
curl --fail --location --proto '=https' \
  https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content \
  --output "$work/lfc.tar.bz2"
python -BS "$O/inputs.py" "$work/lfc.tar.bz2"
F="$PWD/benchmark-results/inputs/lfc227"
curl --fail --location --proto '=https' \
  https://files.pythonhosted.org/packages/48/08/96b1cbe8e7acdc772a2653120b03f7aba0228ef2a8eac4a0bd598f065839/simmer-1.1.1-py3-none-any.whl \
  --output "$work/simmer.whl"
echo "fab39e2c4241ceedb0bb2f912f64b95ce9c578e0cb051eecfb288becb11db779  $work/simmer.whl" | sha256sum -c
```

## Run fresh measurements

Keep the same shell variables. The host used for this study had about
8 GiB of RAM. Choose a new output path every time. For just the main
measurements omit the final argument to [replay.sh](replay.sh).

```bash
bash "$O/replay.sh" "$F" "$work/new-run" "$work/simmer.whl"
```

This installs the wheel in a new directory and reruns the NumPy
reconstruction, stock-only process, dispatch checks, main measurements
and optional registration measurements. The registration launcher uses uv
to supply scikit-image 0.26.0, SciPy 1.18.1 and NumPy 2.5.5. Allow network
access on the first run. See `new-run/METRICS.md`, `new-run/timings.html`
and `new-run/AUDIT.json`. Timings and intervals vary. The study tests
correctness regardless of the resulting speeds.

## Repeat the separate process checks

Use the same inputs and environment. If skipping the timing step,
first install the wheel using
`uv pip install --no-deps --offline --target "$work/new-run/install" "$O"/*.whl`.

```bash
install="$work/new-run/install"
bash "$O/cube.sh" "$F" "$install" "$work/cube"
"${py[@]}" "$O/verify.py" --cube --replay "$work/cube"
bash "$O/registration.sh" "$F" "$work/simmer.whl" "$install" "$work/registration"
for mode in stock wheel; do
  file="registration-$mode.json"
  cmp "$work/registration/$file" "$O/raw/$file"
done
```

The cube check uses fresh workers and allows peak RSS to vary. The
registration check compares the two observed frames, shifts, three
plotting calls, shift text and output FITS in each band. The original
plotting backend is outside this check.

## Optional SDSS spectrum comparison

Use the [spectrum identifier from the Specutils quickstart](https://docs.astropy.org/projects/specutils/en/stable/#getting-started-with-specutils)
and the exact data release in the [pinned tutorial](https://github.com/astropy/specutils/blob/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst#L83).
[The script](spectrum.py) checks the source SHA-256 before reading
any fixed table offsets. This additional check has no timed component.

```bash
curl --fail --location --proto '=https' \
  https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits \
  --output "$work/spectrum.fits"
"${py[@]}" "$O/spectrum.py" "$work/spectrum.fits" > "$work/spectrum.json"
cmp "$work/spectrum.json" "$O/raw/spectrum.json"
```

## Other build and test records

[Source](source.json) and [test](tests.json) manifests have separate
snapshots. The historical [build](dist.sh) and [sdist rebuild](rebuild.sh)
used the local Cargo cache. [MAD qualification](qualify.sh) and
[pin insertion](pin.py) ran before packaging. The supplied tree already
contains the pin. A different native build can trigger reference fallback.
The [full project tests](complete.sh) used local Lightkurve dependencies
and Kepler data. [CCDProc tests](consumer.sh) used another environment.
Those historical paths are specific to the build host. The verification
and measurement instructions above do not need these extra environments.
