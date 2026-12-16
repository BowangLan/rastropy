# First-pass image registration on the Omega Nebula

[Results](REPORT.md) · [Interactive comparison](results.html) · [Design](METHOD.md)
· [Parity and assumptions](PROOF.md) · [Usage](../../wcs-reuse.md#project-a-grid-once)

The [Reproject example](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
reprojects eight 2MASS images and combines them three times. The earlier
scope reused complete answers for the second and third coadds. The new
scope also accelerates the first projection. WCSLIB projects pixel
coordinates in blocks. Rust handles the celestial frame rotation.
The reverse check stays enabled.

## Findings

All 36 full-guide workers matched the previous six array digests and
three rendered plots. The full mosaic took 7.48 s against 13.39 s
for Astropy, a paired ratio of **1.791×** (95% interval 1.781–1.795).
The ratio against the previous build was 1.039× (1.028–1.042), below
the prespecified 5% improvement threshold. Peak resident memory through
the mosaic was 771 MiB in the new build and 633 MiB in stock.

With caching disabled, mapping 31,694,400 positions to eight different
detectors took 9.41 s against 11.40 s (1.212×). Repeating a single
cached map measured 106.910× (100.171–110.320). Including the first
call reduced that ratio to 2.221×. The medium repeat regressed against
the previous build, from 5.78 to 6.16 ms (0.937×, 0.865–0.988).
All 15 stock control comparisons passed. Only the complete guide counts
in the [workflow mix](../../workflow-mix.md). It remains below 100×.

## Evidence

The [public run](https://github.com/BowangLan/rastropy/actions/runs/49821346859)
compared [8ffeda3](https://github.com/BowangLan/rastropy/tree/8ffeda33305c4fa6e8311678453a49d4748518bc)
with [5c43ce1](https://github.com/BowangLan/rastropy/tree/5c43ce132953e2b4869623c49e925da6426c9a9f)
and two independent unmodified Astropy processes. The same four arms
ran once for warmup and eight times in balanced order per job. Each
row uses a separate machine. The input selections overlap.

| Tiles | Hosted job | Raw measurements |
|---:|---|---|
| 2 | [Medium](https://github.com/BowangLan/rastropy/actions/runs/49821346859/job/153504283176) | [medium.json](medium.json) |
| 4 | [Large](https://github.com/BowangLan/rastropy/actions/runs/49821346859/job/153504284151) | [large.json](large.json) |
| 8 | [Super](https://github.com/BowangLan/rastropy/actions/runs/49821346859/job/153504297358) | [super.json](super.json) |

The timing covers the scope around the public Astropy function.
[5b5e07f](https://github.com/BowangLan/rastropy/commit/5b5e07fb4133dc81228916549a15851d71ac4f6d)
then exposed the same first-pass implementation via
`from rastropy.wcs.utils import pixel_to_pixel`. This direct import
does not retain prior answers or patch Astropy. It was tested separately.
For ordinary scripts with Astropy imports, use `--scope pixel-mappings`
or `--scope reproject-mappings` for Reproject with a 256 MiB cache.
Aliases bound before entry can bypass the scope.

The [seeded grid checks](domain.json) compared all output bytes and
selected state on 128 grids containing 11,252,736 positions. Both entry
points ran the Rust path on every grid. The [upstream checks](upstream.json)
use six unedited files and compare ordered outcomes and warnings to
the earlier [stock run](../development285/tests-stock.json).
All 532 passes, 141 skips and 25 warnings agreed. The selection excluded
138 cases with remote data or image comparisons. These are delegation
tests. All 3,514 intercepted calls took the reference path, with no
projections, hits or retained payload. The [observer](../development285/upstream.py)
does not compare warning locations, traceback text or every internal
object. A 17-position runtime check is an additional safeguard against
unexpected numerical differences. Agreement on those samples leaves
the other positions unverified at runtime.

## Reproduce

Use Linux x86-64, uv, Rust and Node.js. Run from the repository root.
Follow the [timing instructions](METHOD.md#repeat) at the measured
revision to time both wheels. For offline analysis after installation,
use this checkout with the published records.

```sh
study=docs/benchmarks/development286
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
PYTHONPATH="$PWD" uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -I -B "$study/qualify.py"
```

Add `--large` to the last command to compare every output bit at
16,777,215, 16,777,216 and 16,777,217 positions. The last input
must delegate to Astropy. These cases need several GiB of free memory.
To replay upstream tests in the locked Reproject environment, continue
in the same shell.

```sh
profile=docs/benchmarks/development269/consumer
out=$(mktemp -d)
export MPLCONFIGDIR="$out/mpl" MPLBACKEND=Agg TZ=UTC PYTHONHASHSEED=0 SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
uv run --project "$profile" --no-sync --locked --with pytest==9.2.0 --with hypothesis==6.170.29 \
    python -B "$study/upstream.py" "$out/upstream.json"
cmp "$out/upstream.json" "$study/upstream.json"
```
