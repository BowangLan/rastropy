# Reusing complete pixel mappings in the Omega Nebula mosaic

[Results](REPORT.md) · [Design](METHOD.md) · [Equality contract](PROOF.md)
· [Usage](../../wcs-reuse.md) · [Interactive comparison](results.html)

The [Reproject guide](https://docs.astropy.org/projects/reproject/en/stable/mosaicking.html)
computes several mosaics from the same eight 2MASS tiles. Reproject's
[interpolator](https://docs.astropy.org/projects/reproject/en/stable/api/reproject.reproject_interp.html)
checks whether pixel coordinates transform successfully in both directions.
The [previous study](../development269/README.md) stored individual WCSLIB
results. That still incurred frame conversion, coordinate object construction
and roundtrip checks on each pass. Here Rust retains the final coordinate
pair after the original check. A repeat requires matching the operation,
both WCS descriptions, shape and **every input coordinate bit**. Reproject
still reads, resamples and combines the current images.

## What changed in the guide

The median full execution took **5.02 seconds**, down from **8.58 seconds**
on stock and **6.18 seconds** with the previous scope. Across eight paired
rounds the speedup over stock was **1.711×** (95% interval 1.695–1.749).
The previous/current ratio was 1.240× (1.231–1.256). Two stock processes
agreed within the specified 5% band. The eight-tile cache stored eight
mappings and served sixteen hits, with 128.6 MiB of payload versus
514.3 MiB previously. Process memory still peaked 133 MiB above stock.
No cache entries remained after exit.

On the separate full-size mapping test the first call took 0.940 s
versus 0.913 s with stock. A repeat took about 11 ms. Counting both
calls yielded 1.916×. The four-tile grid had a first-call regression
against the previous scope (0.940×). The workloads use different CPUs,
so differences between rows cannot establish scaling. These runs concern
repeated grids. Do not expect a speedup on unrelated pointings.

Only the eight-tile execution contributes to [the project panel](../../workflow-mix.md).
The two smaller cuts and isolated mapping calls add no votes. The guide
remains below 100×. These engineering weights do not measure population usage.

## Evidence

The [upstream source selection](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
and [inputs](../development269/inputs.json) are unchanged. The
[workflow](https://github.com/BowangLan/rastropy/actions/runs/49804703655)
ran at [5354ac7](https://github.com/BowangLan/rastropy/commit/5354ac75309c1d21511db78a8594744e29e40255).
Each JSON file contains one untimed warmup round and eight measured
rounds of four independently launched workers. The checksums in
[verify.py](verify.py) refer to the canonical files exported by the jobs.
The recorded revision predates the [edited-frame fix](PROOF.md).
The guard change concerns an additional fallback path. No timing here
is attributed to a subsequent build.

| Tiles | Output rows × columns | Job | Evidence |
|---|---|---|---|
| 2 | 1995 × 514 | [Medium](https://github.com/BowangLan/rastropy/actions/runs/49804703655/job/153445626772) | [medium.json](medium.json) |
| 4 | 2201 × 943 | [Large](https://github.com/BowangLan/rastropy/actions/runs/49804703655/job/153445626935) | [large.json](large.json) |
| 8 | 2201 × 1800 | [Super](https://github.com/BowangLan/rastropy/actions/runs/49804703655/job/153445627066) | [super.json](super.json) |

All 108 processes matched their tier's stock observations. These in turn
matched the [previous stock records](../development269/measurements.json)
for the mosaics, including all six complete image and footprint digests
and three rendered files in the eight-tile case. No tolerance was applied.
This covers the recorded state only. Network responses were replayed.
Raw image bytes can be retrieved using the pinned download manifest.

## Recheck the archive

Run from the repository root with uv, Node.js and a release build. Use
[the original protocol](METHOD.md) at the timed commit for new measurements.

```sh
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
study=docs/benchmarks/development285
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m checks.workflow_notes
```
