# Checking the Kepler and ZTF searches

Run Bash at the repository root on x86-64 Linux. The archived wheel
needs CPython 3.12 and glibc 2.38 or newer. The measured setup used
Python 3.12.16, uv 0.13.13 and Rust 1.100.1. The benchmark pins
logical CPU 2 and uses one numerical thread. Tests also use CPUs 0 and 1.
Use a clean directory for each replay. Leave Python assertions enabled.
Only dependency setup and optional data downloads need network access.

## Verify the publication offline after installing dependencies

The archived checks rely on a trusted copy of this study, with
[the profile](../development211/notebook/pyproject.toml),
[its lock](../development211/notebook/uv.lock) and
[the input list](../development211/notebook/data.json) in place.
The verifier reads the saved outcomes. It needs neither the actual
survey shard nor a fresh run of the star searches.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development237"
P="$PWD/docs/benchmarks/development211/notebook"
inputs="$PWD/docs/benchmarks/development209/raw"
work=$(mktemp -d)
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync --offline python -B "$O/verify.py" > "$work/audit.json"
cmp "$work/audit.json" "$O/AUDIT.json"
uv run --locked --no-sync --offline python -B -m pytest -q \
  -p no:cacheprovider "$O/test_verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/proof.py" > "$work/checks.json"
cmp "$work/checks.json" "$O/raw/proof.json"
python -B -S "$O/check_chart.py"
```

The last check uses Node for the interactive comparison. The verifier
checks the archived sources and tests, package contents, source
distribution, rebuild payloads and test reports. It compares complete
records for reference, gate, warmups and timed trials including input
state, result hashes, route counts, trial order and monotonic clocks.
It recomputes medians, control ratios and paired intervals from the
raw observations. Hash checks cannot authenticate the original author
or prove that the timing environment was free of noise.

## Reproduce the 12 Kepler measurements

The repository contains [the acquired Kepler-69 files](../development209/raw/kepler69-acquisition209/result.json)
and their hashes. The separate consumer environment matches
Lightkurve 2.6.0's pinned dependencies, including Astropy 7.2.4.
The replay first creates unaccelerated observations, then installs the
exact wheel in an isolated target and checks the candidate. The final
process measures all roles. It rejects altered inputs, implementation
hashes and observations. The warning about optional oktopus support
occurs while importing Lightkurve. The searches do not use that module.

```bash
mkdir "$work/profile"
cp "$P/pyproject.toml" "$P/uv.lock" "$work/profile/"
uv sync --project "$work/profile" --locked --python 3.12.16
uv run --locked --offline --no-sync python -B "$O/replay.py" \
  "$inputs" "$work/profile" "$work/repeat"
uv run --locked --offline --no-sync python -B "$O/verify.py" \
  --measurements "$work/repeat/measure.jsonl" > "$work/summary.json"
cmp "$work/repeat/estimates.json" "$work/summary.json"
env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  uv run --project "$work/profile" --locked --offline --no-sync \
  python -B "$O/direct.py" "$inputs" > "$work/direct.json"
```

Pass `--prepare-only` to `replay.py` to check both implementations
without the timing process. Then skip the two lines checking fresh
timings. The direct calculation fits three frequencies per case by SVD
and may vary in its last bits across BLAS builds. Compare it to
[the saved fits](raw/direct.json).

## Additional differential tests

```bash
bash "$O/focus.sh" "$work/repeat"
bash "$O/upstream.sh" "$work/repeat"
env PYTHONPATH="$work/repeat/wheel-install" OPENBLAS_NUM_THREADS=1 \
  uv run --locked --offline --no-sync python -B "$O/stress.py" \
  "$work/repeat/wheel-install" > "$work/stress.json"
cmp "$work/stress.json" "$O/raw/stress.json"
export PYO3_PYTHON="$PWD/.venv/bin/python"
cargo test --locked --lib
cargo clippy --locked --all-targets -- -D warnings
```

The [complete test command](complete.sh) includes the host locations
of the Lightkurve environment and the [short-cadence pilot file](https://github.com/astropy/astropy-data/blob/268364ef8954367a4d3defadd6bf5fc8b1445542/timeseries/kplr010666592-2009131110544_slc.fits).
For a new host adapt the paths or use the commands below. The pilot
file has SHA-256 `b648bf31893ab3eca26260d6c3077ac0e650b712823ae1134381d356fdf64cba`.

```bash
curl --fail --location --output "$work/pilot.fits" \
  https://raw.githubusercontent.com/astropy/astropy-data/268364ef8954367a4d3defadd6bf5fc8b1445542/timeseries/kplr010666592-2009131110544_slc.fits
echo "b648bf31893ab3eca26260d6c3077ac0e650b712823ae1134381d356fdf64cba  $work/pilot.fits" | sha256sum -c
env PYTHONPATH="$work/repeat/wheel-install" PYTHONHASHSEED=0 \
  RASTROPY_BENCHMARK_KEPLER="$work/pilot.fits" \
  RASTROPY_EXPECT_PACKAGE_ROOT="$work/repeat/wheel-install/rastropy" \
  RASTROPY_EXPECT_NATIVE_SHA=f73aca9e25803b8fe93ad98fea63fb229ffe1426d379d7a23d9bcc940f541a13 \
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 \
  taskset -c 0 uv run --offline --locked --no-sync python -B -c \
  'import site,sys;site.addsitedir(sys.argv[1]);import pytest;sys.exit(pytest.main(["-q","tests"]))' \
  "$work/profile/.venv/lib/python3.12/site-packages"
```

The [build](dist.sh) and [rebuild](rebuild.sh) scripts assume empty
build destinations. Run them in a scratch checkout. The native hash
in this source was already admitted by [960 staged tests](raw/qualify.log).
The staging pin script is historical and expects the previous hash list.

## Repeat the ZTF comparisons

Use the original 247,489,315-byte shard. The script checks SHA-256
before reading. It compares both implementations for 512 curves with
32–255 usable observations and 512 with at least 256, in file order
within each group. Use of finite times, magnitudes, positive finite
errors and zero catflags is a study choice.

```bash
curl --fail --location --output "$work/ztf.parquet" \
  https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet
env PYTHONPATH="$work/repeat/wheel-install:$PWD" OPENBLAS_NUM_THREADS=1 \
  uv run --locked --offline --no-sync python -B "$O/survey.py" \
  "$work/ztf.parquet" "$work/repeat/wheel-install" > "$work/survey.json"
cmp "$work/survey.json" "$O/raw/survey.json"
```
