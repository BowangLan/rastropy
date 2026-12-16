# Reusing complete pixel mappings in the Omega Nebula mosaic

[Corrected build](GUARD.md) · [Initial timings](REPORT.md) · [Design](METHOD.md) · [Equality contract](PROOF.md)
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

## Corrected build

The [confirmation run](REPLAY.md) includes an additional guard against
edits to the representation of a cached frame. On the eight-tile
guide, stock Astropy took **13.18 seconds** and the corrected scope
took **7.57 seconds**. The median paired ratio was **1.737×** (95%
interval 1.713–1.747), or 1.241× over the earlier WCSLIB scope.
The control passed. Peak process RSS was 766.4 MiB, up from 633.2 MiB
for stock and down from 1,185.0 MiB for low-level reuse.

On the full output grid a **repeat** coordinate transformation took
12.54 ms, giving a paired ratio of 111.745× (110.913–114.874).
The first call took 1.474 seconds versus 1.412 seconds for stock.
Including both calls yielded **1.899×**. The four-tile first call
regressed against the WCSLIB scope again (0.904×). The corrected
and initial builds ran on different hosts. Interpret ratios within
a single job, without attributing changes between jobs to the guard.

All 108 new worker records matched their initial counterparts on every
recorded scientific observation, including the direct mapping. The
[public jobs](https://github.com/BowangLan/rastropy/actions/runs/49807995936)
used [e9e6ca7](https://github.com/BowangLan/rastropy/commit/e9e6ca709b06a7653e75f9d90a83184129faacba).

| Tiles | Job | Evidence |
|---|---|---|
| 2 | [Medium](https://github.com/BowangLan/rastropy/actions/runs/49807995936/job/153457206522) | [guard-medium.json](guard-medium.json) |
| 4 | [Large](https://github.com/BowangLan/rastropy/actions/runs/49807995936/job/153457207077) | [guard-large.json](guard-large.json) |
| 8 | [Super](https://github.com/BowangLan/rastropy/actions/runs/49807995936/job/153457207160) | [guard-super.json](guard-super.json) |

## Initial build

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

### Initial evidence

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
uv run --locked --no-sync python -B "$study/analysis.py" --guard | cmp - "$study/GUARD.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m checks.workflow_notes
```

## Upstream regression check

The [driver](upstream.py) executes three installed Astropy WCS modules
and three Reproject interpolation and mosaicking modules in each fresh
interpreter. [Stock](tests-stock.json), [initial reuse](tests-scoped.json)
and [corrected reuse](tests-guard.json) use the same six source hashes.
The outcome digest covers the ordered test basename and parameter ID,
phase, outcome and expected failure marker. The warning digest covers
the test identifier and phase, warning class and message. It excludes
file locations and tracebacks. The observer does not compare every
asserted object in the upstream tests.

Each process had 532 passes, 141 skips, 138 deselections and 25 warnings.
The ordered outcome and warning digests matched between the three builds.
These runs exercise delegation. The wrapper saw 3,514 fallbacks and
zero hits per scoped process. Positive dispatch is exercised separately
by the mapping tests and guide. The selection excludes `remote_data` and
`array_compare`. Optional dependency and parametrization skips remain
visible. The stock worker saved a successful report before its first
shell ended with signal 15. A fresh stock interpreter in a separate
process session completed the suite with the same counts and an
identical JSON report, even though its outer shell also ended early.

```sh
profile=docs/benchmarks/development269/consumer
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
out=$(mktemp -d)
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl" SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export PYTHONPATH="$PWD/src:$PWD"
for arm in stock scoped
do
  uv run --locked --project "$profile" --no-sync --with pytest==9.2.0 --with hypothesis==6.170.29 \
    python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
uv run --locked --project "$profile" --no-sync --with pytest==9.2.0 \
  python -B -m pytest -q tests/test_pixel_mappings.py tests/test_wcs_reuse.py tests/test_wcs_cache_state.py tests/test_native_buffers.py
```

For the [boundary checks](qualification.py), use
`uv run --locked --no-sync python -I -B "$study/qualification.py" --large`
on a host with several GiB free. Omit `--large` to check only the smaller limit.
