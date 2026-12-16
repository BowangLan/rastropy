# Parallel WCS projections in the M17 mosaic

[Report](REPORT.md) · [Interactive results](results.html) · [Method](METHOD.md)
· [Parity and limitations](PROOF.md) · [Usage](../../wcs-reuse.md#control-parallel-work)

The [Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
combines eight observed 2MASS images of the Omega Nebula three times.
Rastropy divides large celestial grids into disjoint slices. Each task
uses private WCSLIB projection state. Rust evaluates FK5 rotations with
the Python interpreter lock released. A scope can additionally retain
mappings for the second and third passes.

## Findings

All 36 full-guide visits reproduced the six historical array digests
and three encoded plots. On four eligible logical CPUs the complete
guide took **5.95 s** against **13.04 s** for stock Astropy. The
paired speedup was **2.186×** (95% interval 2.171–2.195). The
same binary with one worker took 7.40 s. The parallel gain against
that baseline was 1.236× (1.229–1.246). Total process CPU time
increased from 7.40 to 8.77 s versus serial. The maximum process
RSS through the mosaic was 788 MiB in parallel, 768 MiB in serial
and 627 MiB for stock. Each accelerated visit projected all eight
grids once and reused them sixteen times.

The two- and four-tile mosaics measured 2.667× and 2.774× over
stock on separate machines. The two-tile uncached detector test
is inconclusive because its stock control interval extended to
1.052×. With eight detectors and no cache, mapping 31,694,400
positions took 3.73 s against 11.05 s for stock (2.959×).

On the largest single grid the cached repeat reached 103.403×
(102.316–105.873). The first and second calls together reached
4.893×. Only the full guide counts in the [project selection](../../workflow-mix.md).
The Reproject workflow remains below 100×.

## Run on your own data

```python
from astropy.wcs import utils
import rastropy

with rastropy.accelerate_pixel_mappings(workers=2) as run:
    x_out, y_out = utils.pixel_to_pixel(source, target, x_in, y_in)
print(run.projected, run.parallel, run.max_partitions)
```

Use `workers=1` to request serial projection. With `workers=None`,
the default, at most four tasks run per mapping. Explicit values
can go up to eight. The implementation accounts for CPU affinity
and grid size. Use `reproject=True, max_bytes=256 * 2**20` to match
the study's mosaic scope. The limit covers retained payload only.

## Public records

[Measured code](https://github.com/BowangLan/rastropy/commit/1c4dc12bb008d9109d51f62816d4e4f163ed1407)
· [Inputs](../development269/inputs.json) · [Runner](run.py)
· [Offline verifier](verify.py)

| Tiles | Job | Measurements |
|---:|---|---|
| 2 | [Medium](https://github.com/BowangLan/rastropy/actions/runs/49895798026/job/153768600646) | [medium.json](medium.json) |
| 4 | [Large](https://github.com/BowangLan/rastropy/actions/runs/49895798026/job/153768600290) | [large.json](large.json) |
| 8 | [Super](https://github.com/BowangLan/rastropy/actions/runs/49895798026/job/153768600609) | [super.json](super.json) |

## Reproduce

Use Linux x86-64 with at least two eligible CPUs, uv, Rust and Node.js.
From the repository root, check the original records and rerun the
numerical checks. The verifier checks digests, observations, controls,
round order, cache and worker behavior. It also tests 11 corruptions
per job. New seeded runs check bytes against Astropy on the same host.
The archive includes the original host's CPU limit and output digest.

```sh
study=docs/benchmarks/development290
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/qualify.py"
```

To repeat the six upstream files and run all mapping unit tests with
Reproject installed, continue in the same shell.

```sh
profile=docs/benchmarks/development269/consumer
out=$(mktemp -d)
export MPLCONFIGDIR="$out/mpl" MPLBACKEND=Agg TZ=UTC PYTHONHASHSEED=0 SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
uv run --project "$profile" --locked --no-sync --with pytest==9.2.0 python -B -m pytest -q tests/test_pixel_mappings.py
uv run --project "$profile" --locked --no-sync --with pytest==9.2.0 --with hypothesis==6.170.29 \
    python -B "$study/../development286/upstream.py" "$out/upstream.json"
cmp "$out/upstream.json" "$study/upstream.json"
```

To collect fresh times from a clean checkout, use the following commands.
The timing script prepares its own environments, downloads verified
inputs and builds a release wheel. The report requires all three
jobs, matching historical observations and compatible dependency
versions. Its output goes to the fresh directory.

```sh
study=docs/benchmarks/development290
out=$(mktemp -d)
for cut in medium large super; do
    bash "$study/measure.sh" "$cut" "$out/$cut" || exit 1
done
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/analysis.py" --fresh "$out" > "$out/REPORT.md"
```
