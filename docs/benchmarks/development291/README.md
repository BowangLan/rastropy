# Sampling observed images of the Omega Nebula

[Timings and memory](REPORT.md) · [Interactive results](results.html)
· [Protocol](METHOD.md) · [Proof boundaries](PROOF.md)
· [Usage](../../wcs-reuse.md#resample-fits-images-in-reproject)

A shared WCS solution for two exposures says where to sample the
second image. The science data can be different. This study keeps
the [previous parallel mapping algorithm](../development290/README.md)
in both accelerated configurations. The new one reads each image
directly in Rust, clips each coordinate to Reproject's pixel bounds
and follows SciPy's interpolation order. It handles either byte
order, including the original big-endian 32-bit FITS exposures.
Memory for the sampling result is released after each plane.

## Complete mosaics

The [original Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
took **5.24 s** with accelerated coordinates and image sampling,
**5.67 s** with accelerated coordinates alone and **11.04 s** with
stock packages. The paired speedup was **2.105×** over stock
(95% interval 2.085–2.121) and **1.081×** over mapping alone
(1.077–1.089). The previous publication used a different CPU.
This experiment measures both configurations together on one host.
Peak resident memory was 793 MiB in both accelerated configurations
and 699 MiB in stock. Process CPU time was 7.43 s with Rust sampling
and 7.87 s with mapping alone.

All 36 full-guide processes reproduced the original six array digests
and three plots. The sampler handled 24 plane calls per complete
guide with no fallback. Both accelerated configurations performed eight
new projections and reused them sixteen times. Two- and four-exposure
coadds measured 3.097× and 3.421× over stock. Only the eight-exposure
guide carries weight in the [project mix](../../workflow-mix.md).
It remains below 100×.

## Sampling diagnostics

Across 31,694,400 output positions on eight detector grids, bilinear
sampling took 145 ms with Rust versus 509 ms with stock packages
(3.499×). Nearest neighbor took 141 ms versus 522 ms (3.666×).
The two-exposure nearest-neighbor result and the four-exposure
bilinear result are inconclusive. Their stock/control intervals
crossed the upper stability limit of 1.05. All three mosaic controls
passed.

The two controls execute the same unmodified packages. The mapping-only
arm also uses Reproject's original sampler, after running a mosaic with
different allocation patterns. Its diagnostic time can differ from stock.
The component tests measure one fixed order of nearest then bilinear calls.
They include off-detector positions across the whole output field. The
coadds instead restrict each image to a bounding region. Each size runs
on its own host. Compare configurations within the same row.

## Try it

Install with [uv](../../../README.md#install-with-uv) and the supported
[dependencies](../development269/consumer/pyproject.toml). For existing
scripts using Reproject, run

```sh
uv run python -m rastropy --scope reproject-mappings --audit mosaic.py
```

Use `rastropy.accelerate_pixel_mappings(reproject=True, max_bytes=256 * 2**20)`
to cover just the relevant part of a program. Add `interpolate=False`
for the mapping-only comparison. The direct `pixel_to_pixel` import
only transforms coordinates.

## Public measurements

[Measured revision](https://github.com/BowangLan/rastropy/commit/7faf7cb9a29d23cf2c01cbfe23d8e2a51476edba)
· [Original files](../development269/inputs.json) · [Runner](run.py)
· [Observations](observe.py) · [Verification](verify.py)

| Exposures | Job | Records |
|---|---|---|
| 2 | [Medium](https://github.com/BowangLan/rastropy/actions/runs/49909152590/job/153817237493) | [medium.json](medium.json) |
| 4 | [Large](https://github.com/BowangLan/rastropy/actions/runs/49909152590/job/153817237682) | [large.json](large.json) |
| 8 | [Super](https://github.com/BowangLan/rastropy/actions/runs/49909152590/job/153817237800) | [super.json](super.json) |

## Reproduce

Use Linux x86-64 with two or more eligible CPUs, uv, Rust and Node.js.
Check the archives, verify the estimates and run the solver from the
repository root.

```sh
study=docs/benchmarks/development291
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The archived checks include 108 independent workers and 33 negative
controls for the schedule, binary, outputs, clocks, dispatch and scope
cleanup. To run the differential tests and replay unmodified upstream
test modules, continue in the same shell.

```sh
profile=docs/benchmarks/development269/consumer
out=$(mktemp -d)
export MPLCONFIGDIR="$out/mpl" MPLBACKEND=Agg TZ=UTC PYTHONHASHSEED=0 SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
uv run --project "$profile" --locked --no-sync --with pytest==9.2.0 python -B -m pytest -q tests/test_wcs_sample.py
uv run --project "$profile" --locked --no-sync python -B "$study/qualify.py"
uv run --project "$profile" --locked --no-sync --with pytest==9.2.0 --with hypothesis==6.170.29 \
    python -B "$study/upstream.py" "$out/upstream.json"
cmp "$out/upstream.json" "$study/upstream.json"
```

Add `--limits` to the qualification command to test both sides of the
16,777,216-position limit. Allow several GiB of free memory. For
fresh timings on a clean checkout the launcher installs the locked
dependencies, builds a wheel, checks downloaded input content and saves
the coordinate planes and worker records separately. Keep each output
directory until the analysis finishes.

```sh
study=docs/benchmarks/development291
out=$(mktemp -d)
for cut in medium large super; do
    bash "$study/measure.sh" "$cut" "$out/$cut" || exit 1
done
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/analysis.py" --fresh "$out" > "$out/REPORT.md"
```
