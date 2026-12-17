# Uncertainty estimates for SDSS quasars

[Timings](REPORT.md) · [Interactive results](results.html) · [Experiment design](METHOD.md) ·
[Correctness and limitations](PROOF.md) · [Library usage](../../statistics.md#delete-one-jackknife)

Use `jackknife_stats` on measured differences between pipeline and visual
redshifts. The [example](../../../examples/sdss_jackknife.py) opens the
546,856-row SDSS DR12Q superset and writes an ECSV file. Each redshift
bin gets a jackknife mean, median and standard deviation with bias,
standard error and nominal confidence limits. The largest cut uses
283,225 actual observations. The three cuts overlap. This analysis
does not contribute a project vote to the [workflow mix](../../workflow-mix.md).

## Measurements

The complete analysis ran **9.59×, 26.53× and 42.75×** as fast as
unmodified Astropy across the three sizes. On the largest sample the
median time fell from 20.29 seconds to 0.475 seconds, with an interval
of 41.84–43.32× for the paired speedup. The highest recorded worker
RSS was 565.9 MiB on stock and 222.9 MiB on Rastropy. Streaming NumPy
used 219.9 MiB and took 17.40 seconds.

All twelve hosted stock comparisons passed the stability check. The
prepared means and medians exceeded 100× on each sample. On 7,441
observations their paired ratios were 519.20× and 3,637.21×. The
standard deviation on that same sample ran 12.78× faster. Its second
pass still processes every squared deviation for every deletion.
None of the three complete analyses reached 100×.

The [public benchmark](https://github.com/BowangLan/rastropy/actions/runs/50178310473)
uses [95f4838](https://github.com/BowangLan/rastropy/commit/95f48385673f1e18fbfb50c2d7c01c40b09bdbb0)
with one CPU per runner. The stock controls and the streaming NumPy
alternative use separate processes without Rastropy. The streaming
baseline avoids the dense matrix but recomputes each statistic for
every deletion. All workers run the same survey cuts, summary and export.

The [first attempt](https://github.com/BowangLan/rastropy/actions/runs/50175865240)
stopped during download on every runner. The [recovery workflow](https://github.com/BowangLan/rastropy/commit/28290266d40fe0947cd05dd14ab7e9d9f941f689)
verified the [SDSS mirror](https://dev-mirror.sdss.org/sas/dr12/boss/qso/DR12Q/)
against the same SHA-256 before running the original source. It retained
all 5,208 calls, including warmups and individual batch members.
The [second set of measurements](validation/REPORT.md) used the
locally cached catalog and a release installation from public Git
in a fresh uv environment. It ran sequentially on one logical CPU on a
shared host. The largest complete analysis measured **41.92×** with a
95% interval of 40.59–44.32×. The other eleven local comparisons did
not meet the control stability criterion and have no speed verdict.
The two campaigns are reported separately.

## Run the analysis

From the repository root with uv and Rust, use the same catalog file
for a reference run and a scoped run. This example requires curl and
a Linux x86-64 machine with enough memory for the reference run.

```sh
uv sync --locked --python 3.12.16
uv run --locked --no-sync maturin develop --locked --release
out=$(mktemp -d)
file="$out/Superset_DR12Q.fits"
curl --proto '=https' -fsSL https://dev-mirror.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits -o "$file"
echo "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84  $file" | sha256sum -c -
uv run --locked --no-sync python examples/sdss_jackknife.py "$file" "$out/stock.ecsv" --tier medium
uv run --locked --no-sync python -m rastropy --scope jackknife --audit examples/sdss_jackknife.py "$file" "$out/fast.ecsv" --tier medium
cmp "$out/stock.ecsv" "$out/fast.ecsv"
```

Look for three Rust dispatches in the medium example. To run all 199
bins, choose `--tier super` and a new output path. Keep the bins when
running the original routine. A single 283,225-row resampling matrix
would need over 590 GiB. The published comparisons never allocate
that matrix or infer a timing from its size.

## Verify

Use the same environment and a full Git checkout. Node.js checks
the selector and the plotted intervals. The program `prove.py` also
requires Z3. Omit `--git` in a shallow clone.

```sh
export PYTHONPATH="$PWD/src:$PWD"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
study=docs/benchmarks/development309
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/analysis.py" --local | cmp - "$study/validation/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/qualify.py" --large --sdss "$file" | cmp - "$study/qualification.json"
uv run --locked --no-sync python -B "$study/upstream.py"
uv run --locked --no-sync python -m pytest -q tests/test_jackknife.py tests/test_native_buffers.py
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" uv run --locked --no-sync python -B "$study/replay.py" "$file" > "$out/replay.json"
```

The independent [local replay](local.json) records nine survey exports
and 27 prepared calls. Compare the `gate` fields across hosts. Host
identifiers and compiled binaries need not match. The [upstream test
record](upstream.json) includes all nine installed statistics test files.
Both processes ran 241 tests successfully with six skips. Only one
upstream test invoked the Rust path, so the new differential and
[boundary tests](qualification.json) are essential.

To collect fresh timed data, follow the [measurement commands](METHOD.md#independent-run)
and pass `--records "$out/records"` to `verify.py` and `analysis.py` for each
runner's output. The verifier checks results, sources, schedule, batch
sizes, counters, timings and memory. It rejects 17 deliberately corrupted
copies of each record. It checks 10,416 calls across the two campaigns.
The current [download script](measure.sh) checks the mirror first and
then the original host if needed. It checks the same catalog hash on
either path. The current manual workflow and transport script may differ
from the measured checkout. A new output profile or a change in the
measured library or timing code requires independent review.
