# How much time does reusing coordinates save?

The [Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
builds a mosaic of the Omega Nebula (M17) from eight 2MASS exposures.
On one CPU it took **10.43 seconds with stock Astropy and 5.55 seconds
with Rastropy**. Peak process memory rose from 631 to 766 MiB.
The two smaller reductions use the first two or four exposures and omit
the guide's extra mosaic and plots.

## Full elapsed time

Read each pair of bars separately. Shorter means faster. Each row ran on
its own host with a second stock process to check timing stability. All
three repeats passed the [predeclared check](METHOD.md). The bars show
medians of eight fresh processes per implementation. Speedups are medians
of within-round ratios, so dividing the printed times can give a slightly
different answer.

<picture>
  <source media="(max-width: 640px)" srcset="wall-mobile.svg">
  <img src="wall.svg" alt="Elapsed time compared with stock Astropy. Two tiles ran 2.03× as fast, four tiles 2.11× and the complete eight-tile guide 1.88×.">
</picture>

## Final pass with background matching

This pass is **part of the total above**. Each exposure is reprojected
onto a grid that the first pass has already calculated. Rust can sample
the current detector pixels using the retained coordinates. The timing
includes the coadd and background matching. It excludes creating the
first mapping and rendering the plots.

<picture>
  <source media="(max-width: 640px)" srcset="final-mobile.svg">
  <img src="final.svg" alt="Final pass compared with stock Astropy. Two tiles ran 17.30× as fast, four tiles 15.33× and eight tiles 13.71×.">
</picture>

## What changed in this build?

The previous Rastropy build already accelerated WCS construction, projection,
coordinate reuse and interpolation. On each repeat it still built a mesh,
copied the cached coordinates and stacked the axes in reverse order.
The new Rust sampler reads the x and y pairs in place after verifying
the entire original grid. It never retains image values.

For eight tiles the last pass took **199 ms in the previous build and
172 ms in this build**. That is a 1.16× paired improvement. For the full
guide the change was 1.01×, below the prespecified 5% threshold. The
[paired results](REPORT.md) include both baselines, intervals, CPU
time and memory. Only the eight-tile guide contributes to the
[project comparison](../../workflow-mix.md). It falls short of 100×.

## Use the same calls

Keep the imports and wrap the existing calls, including WCS creation,
inside both scopes. This example assumes an image HDU, a target FITS
header and an output shape in rows and columns.

```python
from astropy.wcs import WCS
from reproject import reproject_interp
import rastropy

with (
    rastropy.accelerate_wcs_headers(),
    rastropy.accelerate_pixel_mappings(
        reproject=True, max_bytes=256 * 2**20, workers=1
    ) as maps,
):
    target = WCS(target_header)
    first, _ = reproject_interp(hdu, target, shape_out=shape)
    second, _ = reproject_interp(hdu, target, shape_out=shape, order="nearest-neighbor")
print(maps.projected, maps.grid_samples, maps.sample_fallbacks)
```

The guide itself uses bilinear sampling in all three passes. Each measured
eight-tile process with the new build used eight projections and 24 Rust
sampling calls. Of these, 16 read a retained grid directly. The unscored
trace also recorded 80 native header preparations. The [scope reference](../../wcs-reuse.md)
describes supported versions, array layouts, invalidation and fallbacks.

## Check the evidence

All 108 processes across the three jobs matched their archived scientific
observations. The full guide covers 26 code units, six image and footprint
arrays, WCS headers, three renders, streams, warnings, service requests and
the final random state. See the [proof obligations](PROOF.md) for what
the symbolic checks establish and the remaining gaps. The [input
manifest](../development269/inputs.json) and [data credits](../development269/README.md)
identify the observed exposures.

From the repository root in a full clone on Linux x86-64, verify the
[record hashes](pins.json) and pinned source files, test the verifier
against deliberately altered data and regenerate the report and figures
in memory. Omit `--git` in a shallow checkout.

```sh
uv sync --python 3.12.16 --locked --extra benchmark-data --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
study=docs/benchmarks/development311
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

Run the integration tests with the pinned consumer. The release build
above places the extension under `src/rastropy`.

```sh
consumer=docs/benchmarks/development269/consumer
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B -m pytest -q tests/test_pixel_mappings.py tests/test_wcs_sample.py tests/test_m17*.py
```

To compare tests shipped with Astropy and Reproject, use a fresh directory.
The [observer](upstream.py) runs the same six installed modules with a
fixed seed, offline, excluding `remote_data` and `array_compare`. The
`compare` step checks test file hashes, versions, ordered outcomes,
warning digests and counts. The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50200072030)
reported 532 passes in each process with identical warnings. Its
[dispatch counts](upstream.json) cover Rust sampling and fallback.
The integration tests above also require direct grid hits.

```sh
out=$(mktemp -d)
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
for mode in stock current compare
do
    export MPLCONFIGDIR="$out/mpl-$mode" XDG_CACHE_HOME="$out/cache-$mode"
    export HYPOTHESIS_STORAGE_DIRECTORY="$out/hypothesis-$mode"
    uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 --with hypothesis==6.170.29 python -B "$study/upstream.py" "$mode" "$out"
done
```

## Repeat the experiment

Use the [measured revision](https://github.com/BowangLan/rastropy/tree/71e2a3508d86d287c6aceca66f92c433c7afdc3c)
in a separate worktree. Each job fetches the pinned inputs, builds both
release wheels, checks the installed code and writes `run.json` in a new
directory. The optional last command tests the 16,777,216-position limit
with a separate 1 GiB mapping budget. Allow several GiB of RAM.

```sh
work=$(mktemp -d)
git worktree add --detach "$work/source" 71e2a3508d86d287c6aceca66f92c433c7afdc3c
for tier in medium large super
do
    (cd "$work/source" && bash "$study/measure.sh" "$tier" "$work/$tier")
done
uv run --locked --no-sync --project "$consumer" python -B "$study/boundary.py" "$work/super/inputs" --large
```
