# Apparent catalog benchmark plan

The question is how long it takes to turn a local catalog of detections
into one angular separation from the Sun for every row. The input is the
[NEOWISE year-one single-exposure catalog](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html).
Treat J2000 directions as ICRS and the supplied MJDs as UTC. Compute
geocentric apparent directions at those timestamps. Recovering spacecraft
pointing and true exposure midpoints would require additional data.

## Independent parity comparison

The [six-region check](../../../benchmarks/gcrs_catalog.py) reads every
row of the first six separate HEALPix k5 parts under k0=0. Verify each
file by SHA-256. Use a fresh Python process per full region per library.
Keep file order. Compare the stock Astropy imports to the same program
with local imports, without acceleration scopes. This checks 4,498,894
detections. The first region is also the source of the timing study.
These six files are not six independent performance votes.

Record public classes separately. Require the local Time and SkyCoord
subclasses where expected and Astropy's original SkyCoord for the Sun.
Check the byte hashes of both Julian date parts, cache keys, time
metadata, observation time aliasing, input columns, spherical components,
final angle values, shapes, strides, flags, units and warning lists.
Check that scoped bindings return to their original identities and
require native dispatch on the candidate. These checks leave class
identity, pickle compatibility and other [obligations](PROOF.md) open.
The 12 parity workers have no timing vote.

## Primary timing experiment

Use the [four-arm benchmark](../../../benchmarks/apparent_benchmark.py)
and a release wheel from [83c7265](https://github.com/BowangLan/rastropy/commit/83c7265ea21f854eb161f32c0761fbd39b303223).
The selected sizes are nested file prefixes from the
[first cell](https://nasa-irsa-wise.s3.us-west-2.amazonaws.com/wise/neowiser/catalogs/p1bs_psd/healpix_k5/year1/neowiser-healpix_k5-year1.parquet/healpix_k0=0/healpix_k5=0/part0.snappy.parquet).

| Tier | Detections | Distinct MJDs |
|---|---:|---:|
| Medium | 8,192 | 32 |
| Large | 65,536 | 101 |
| Super | 732,246 | 309 |

* **A and B** are independent stock Astropy processes. They must finish
  without importing Rastropy.
* **C** keeps Astropy classes and functions and opens
  `accelerate_observing()` and `accelerate_time_scales()` for one task.
* **L** switches the coordinate and time imports to Rastropy. There is
  no acceleration context. This differs from the earlier study's
  [mixed approach D](../development262/METHOD.md), which kept the
  Astropy classes and used two scopes.

Pin each worker to the same Linux logical CPU and use a fixed Python hash
seed, UTC, a noninteractive plotting backend and single numerical threads.
Use one fresh process per job. Hash the full local file, open the bundled
IERS data and warm up on 256 rows outside the timer. The input thus
represents warm file access. All arms use the same Python trial function.
Do not schedule these timings alongside the local test or parity batches.

**Primary measure** is elapsed wall time from before context entry
through opening the Parquet file, reading three columns, constructing
the times and sky catalog, computing solar positions, transforming
to GCRS, calculating angular separation and exiting the contexts.
Process CPU for the whole task and wall time inside the transform are
diagnostics. The process RSS high-water mark includes initialization,
warmup and result checks. The output hashes and dispatch checks are
outside the timed work or in separate correctness runs.

For each size first run A, C and L once for parity and dispatch.
Then run eight rounds in [balanced order](../../../benchmarks/index_order.py).
Each arm occupies every position twice and each directed neighboring
pair appears twice. All 35 records per size must pass the same output
checks. Retain every result including slowdowns and unstable controls.
Reject incomplete journals and duplicate output paths.

Use the ratio of medians A/B, A/C and A/L. Compute paired percentile
intervals with all 8^8 ordered bootstrap draws, compressed by their
multiplicities. A comparison qualifies only when the 95% A/B interval is
contained in [0.95, 1.05] **and** the lower 95% bound on whole-task speedup
is at least 100. Assume exchangeable paired rounds on this machine.
There is no correction for multiple comparisons. No historical timings
enter the estimates. These measurements do not add a project to the
[downstream denominator](../../workflow-mix.md).

## Reproduce with uv

From the repository root on Linux, use an available CPU in place of 2.
The six parity inputs occupy about 970 MiB. A timing-only run needs
just the first part, available via `benchmarks.apparent_benchmark fetch`.

```sh
uv sync --locked --extra benchmark-data --python 3.12 \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -m benchmarks.gcrs_catalog fetch
uv run --locked --no-sync python -m benchmarks.gcrs_catalog run --cpu 2
uv run --locked --no-sync python -m benchmarks.gcrs_catalog audit
uv run --locked --no-sync python -m benchmarks.apparent_benchmark run --cpu 2
uv run --locked --no-sync python -m benchmarks.apparent_benchmark audit
```

To inspect the published workers offline, use the audit commands with
`--output docs/benchmarks/development263/raw/cells.jsonl` for the first
and `--output docs/benchmarks/development263/raw` for the second.
