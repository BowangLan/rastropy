# How much faster is an image mosaic?

The [Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
reduces eight 2MASS images of the Omega Nebula (M17). On one CPU
the original guide took **13.12 s**, the previous Rastropy settings
took **6.92 s** and the new settings took **5.87 s**. That saves
about **7.24 s** relative to stock and **1.04 s** relative to the
previous settings. Peak RSS rose from 631 MiB to 770 MiB over stock.

[Switch baselines offline](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development352/compare.html) ·
[All intervals and memory](REPORT.md) · [Correctness limits](PROOF.md) ·
[Try it with uv](../../wcs-reuse.md#checking-small-fields)

Save the HTML and open it in a browser. Switch between the original
packages and the previous settings to isolate the effect of the new check.

## Full elapsed time

Each row has its own scale and host. Read shorter bars as faster.
Blue uses Astropy 7.2.4 and Reproject 0.21.0. Teal adds WCS header
preparation, projection, caching and image sampling. Red also enables
the small-field return check. The numbers on the right compare red
with blue. Speedups use paired ratios, so dividing the rounded median
times can give slightly different numbers.

<picture>
  <source media="(max-width: 640px)" srcset="wall-mobile.svg">
  <img src="wall.svg" alt="Full job speed relative to stock. Two images 3.03×, four images 3.32×, full eight-image guide 2.23×.">
</picture>

The two smaller reductions include two passes over the first two or four
images. Only the eight-image job includes the full guide with local input,
sky coordinates, three coadds and plots. It is the only one that counts
in the [ten-project comparison](../../workflow-timings.md).

## First coadd

<picture>
  <source media="(max-width: 640px)" srcset="first-mobile.svg">
  <img src="first.svg" alt="First coadd relative to stock with new coordinate grids. Two images 1.99×, four images 2.10×, eight images 1.96×.">
</picture>

For each sky position, Reproject asks where it falls on the detector,
then checks whether the reverse transformation lands within one pixel
of the starting point. The forward pixel values still come from the same
projection. Where the [geometric test](../../../rust/src/wcs_roundtrip.rs)
succeeds, the reverse decision takes less work. In the eight-image case
the first pass fell from **2.58 s to 1.55 s** relative to prior Rastropy.

## Final coadd

<picture>
  <source media="(max-width: 640px)" srcset="final-mobile.svg">
  <img src="final.svg" alt="Background matching relative to stock on reused grids. Two images 16.40×, four images 15.04×, eight images 15.15×.">
</picture>

Both Rastropy settings already have the coordinates for this pass.
The 15.15× gain over stock includes [coordinate reuse](../development311/README.md).
No size cleared the [declared threshold](METHOD.md) for an additional
gain on the final pass. These pass times are inside the full job.

## What changes in the code?

The example shows a single image call inside the reduction. Use independent
inputs for each run. The timed guide keeps the scopes open across passes.
Change only `bounded_roundtrip` to `False` to select the teal configuration.

```python
from reproject import reproject_interp
import rastropy as rt

original = reproject_interp((image, detector), target, shape_out=shape)
with rt.accelerate_wcs_headers(), rt.accelerate_pixel_mappings(
    reproject=True, workers=1, max_bytes=256 * 2**20, bounded_roundtrip=True
):
    accelerated = reproject_interp((image, detector), target, shape_out=shape)
```

## Check the evidence

In a checkout with uv, run these commands to check the existing records.
The verifier checks identities, dispatch, outputs, timing controls and
deliberately corrupted examples. Pass `--git` to the verifier in a full
clone to compare the source hashes with the measured revision as well.

```sh
study=docs/benchmarks/development352
uv sync --locked --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_roundtrip_charts.py
```

To remeasure, use a fresh worktree of the [timed revision](https://github.com/BowangLan/rastropy/tree/9583f7c22e246ae8dd00389f7ccc50e39abcf5b2)
on Linux. The driver checks the code diff, retrieves the pinned images,
builds a release wheel and writes each set of 36 observations to a new
directory. Local hardware and timing variation affect the results.

```sh
work=$(mktemp -d)
git worktree add --detach "$work/source" 9583f7c22e246ae8dd00389f7ccc50e39abcf5b2
for tier in medium large super
do
    (cd "$work/source" && bash "$study/measure.sh" "$tier" "$work/$tier")
done
```

Use the current checkout for the additional independent [coordinate](audit.py)
and [boundary](boundary.py) checks. Allow several GiB for the largest case.

```sh
consumer=docs/benchmarks/development269/consumer
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B -m pytest -q tests/test_pixel_mappings.py tests/test_wcs_sample.py tests/test_wcs_roundtrip.py tests/test_script.py::test_reproject_bounded_cli
uv run --locked --no-sync --project "$consumer" python -B "$study/audit.py" "$work/super/inputs"
uv run --locked --no-sync --project "$consumer" python -B "$study/boundary.py" "$work/super/inputs"
uv run --locked --no-sync --project "$consumer" python -B "$study/boundary.py" "$work/super/inputs" --large
```

For the six installed Astropy and Reproject test modules, the
[separate hosted comparison](https://github.com/BowangLan/rastropy/actions/runs/50393131397)
uses the same observer in two fresh interpreters. Repeat locally with
the consumer and `PYTHONPATH` from above.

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
