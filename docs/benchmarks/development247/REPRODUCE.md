# Reproducing the clipped-light-curve study

Use Bash in the repository root with the development archives present.
The tested configuration was Linux x86-64, glibc ≥ 2.38, CPython 3.12.16,
uv 0.13.13, Rust 1.100.1, Astropy 7.2.4, NumPy 2.5.5 and PyArrow 23.0.0.
The measurement worker is restricted to CPU 2. Other scripts use CPUs 0
and 1. If those CPUs are unavailable, a different affinity requires an
explicitly labeled new design and identity check. Keep Python assertions
enabled. Use a new output directory for each complete replay.

## Offline observations and tests

The first synchronization can require network access. After that,
checking the archived timings and running the verifier tests needs
no survey download. The archived wheel includes the Rust extension.

```bash
set -euo pipefail
O="$PWD/docs/benchmarks/development247"
work=$(mktemp -d)
unset RASTROPY_DISABLE_ACCELERATION PYTHONPATH
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked -j 1'
uv pip install --offline --no-deps --target "$work/wheel-install" "$O"/*.whl
py=(uv run --locked --offline --no-sync python -B)
"${py[@]}" "$O/verify.py" > "$work/audit.json"
cmp "$work/audit.json" "$O/AUDIT.json"
PYTHONPATH="$work/wheel-install" "${py[@]}" -m pytest -q -p no:cacheprovider \
  "$O/test_verify.py"
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
```

The last command needs Node and checks each interactive view using an
in-memory DOM. The verifier checks the pinned pre-timing plan, package
payloads, reference observations, wheel admission, trial order, metadata,
result digests, test records and raw timings. It recomputes all estimates.
The hashes bind the artifacts to this checkout. They are not an externally
signed attestation of the host or the correctness of the experiment.

## Fresh measurements

This [public IRSA shard](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
is about 247 MB. Reuse a matching file or download the one below.
Run without concurrent builds or tests. The test host had about 8 GB
RAM. The repeated Astropy calls can take tens of minutes.

```bash
path="$work/part0.snappy.parquet"
curl --fail --location --proto '=https' \
  'https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet' \
  -o "$path"
echo "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30  $path" | sha256sum -c
bash "$O/replay.sh" "$path" "$work/new-run"
```

[The launcher](replay.sh) verifies the original run, installs the wheel
in a new location, runs independent stock references, tests both native
routes, and starts timing only after admission. Its `raw` folder contains
the three new journals. Open `timings.html` locally or read `METRICS.md`
and `AUDIT.json`. The frozen observations must match on replay. The wall
times and confidence intervals can change. No result is extrapolated.

## Additional proof and comparison checks

```bash
PYTHONPATH="$work/wheel-install" "${py[@]}" "$O/stress.py" \
  "$path" "$work/wheel-install" > "$work/stress.json"
uv run --locked --no-sync --with z3-solver==4.15.4.0 \
  python -B "$O/proof.py" > "$work/proof.json"
for f in stress proof; do
  cmp "$work/$f.json" "$O/raw/$f.json"
done
bash "$O/memory.sh" "$path" "$work/memory"
bash "$O/focus.sh" "$work"
bash "$O/upstream.sh" "$work"
```

The [isolated memory run](memory.py) needs Linux and both archived wheels.
It writes two input arrays and the process samples into the new memory
directory. Each operation starts a new Python process. The recorded
high-water marks include the loaded table and imports. A previous
exploratory invocation stopped at the previous wheel's lazy module
import. The corrected script imports the table module before recording
the binary identity and runs the entire comparison afresh.

The project tests use the repository's frozen test version. The full
run also used an auxiliary Lightkurve environment and a Kepler file
at the host-specific paths listed in [complete.sh](complete.sh).
The [consumer rerun](../development244/consumer.sh) used a separate
CCDProc environment. Neither environment is needed for the ZTF worker.
[The earlier source scan](../development246/incidence.py) takes a directory containing the exact
[ten archives](../development229/releases.json), each under the
specified filename. It checks the SHA-256 before parsing with Python 3.12.
[The existing survey](../development229/SURVEY.md) documents the public
call inventory, including exclusions. Run `python -BS "$O/recurrence.py"`
to verify the selected 107 names against the four archived test suites.

## Build provenance

The development source manifest and test manifest are in [source.json](source.json)
and [tests.json](tests.json). The tar files hold the corresponding bytes.
The [wheel and source build script](dist.sh) expects the source snapshot
in place, a working offline Cargo cache and the uv environment above.
[The independent rebuild](rebuild.sh) compares the Python modules and
extension in two wheel ZIP files. Build timestamps, archive metadata
and native code built on different systems can differ. A fresh native
digest requires qualification for binary-specific fast paths before it
is added to the accepted set. The historical [qualification](qualify.sh)
and [pin insertion](pin.py) scripts operate on sources **before** this
digest was added. The supplied snapshot already includes that update.
