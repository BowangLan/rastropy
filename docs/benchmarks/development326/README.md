# Removing cosmic rays from a Palomar exposure

[Timing tables](REPORT.md) · [Method](METHOD.md) · [Parity](PROOF.md) ·
[Interactive comparison](compare.html) · [Input contract](../../ccdproc-spatial.md#tiled-detector)

The [Palomar LFC observation](https://doi.org/10.5281/zenodo.3254683)
has 8,586,240 pixels including overscan. On one logical CPU the full
CCDProc call took **12.959 seconds**. The default Rastropy scope took
**1.675 seconds** and the optional tiled detector took **0.372 seconds**.
Peak memory went from 691.5 MiB for stock and 695.7 MiB for the default
to 377.5 MiB with the new detector. All masks and cleaned image bytes
matched, including in a separate [local replay](local.json).

Open [compare.html](compare.html) locally to switch sizes and see
all three configurations on the same host. The chart below compares
the original packages with the optional detector.

<picture>
  <source media="(max-width: 640px)" srcset="detector-mobile.svg">
  <img src="detector.svg" alt="CCDProc versus accelerate_ccdproc with fused_lacosmic=True. Cosmic-ray cleaning ran 34.62× as fast on 512 by 544 pixels, 33.27× on 1,536 by 1,568 and 34.82× on the full Palomar frame. The complete reduction guide ran 5.57× as fast as stock.">
</picture>

## Which setting to use

Call the normal CCDProc function with the gain and read noise for your
own detector. The settings below match the Palomar measurement.

```python
import ccdproc
import rastropy

with rastropy.accelerate_ccdproc(fused_lacosmic=True) as run:
    cleaned = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
print(run.detectors, run.detector_iterations)
```

Each Palomar measurement ran four iterations and returned both the
cleaned image and the accumulated mask. FITS reading and construction
of the input CCDData were outside the clock. The two smaller fields
are nested regions of the same frame. Their paired gains over the
default were 4.38× and 4.51×. The full frame reached 4.48× over the
default (95% interval 4.44–4.49×) and 34.82× over stock (34.30–35.49×).

For the [CCDProc reduction guide](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
omit the option. Its 100 × 232 image needs just one iteration. Across
32 rounds the whole guide took 107.51 ms with stock, 18.41 ms with
the default and 19.23 ms with fusion. The paired default / fused
ratio was **0.948×** (0.937–0.967). This is a regression. Image size,
iteration count, other guide costs and the runner all differ from the
Palomar experiment. The measurements cannot isolate the cause or
establish a general size threshold for using the option.

The [project comparison](../../workflow-timings.md) retains the
[default measurement](../development325/REPORT.md). Both guide
measurements fall below 100×. Only the full guide occupies a project
slot. The detector images have no extra weight.

## Where the work went

The default scope accelerates separable medians inside Astro-SCRAPPY.
The optional path also handles the detector loop. It evaluates the
four subpixels of each Laplacian response directly. Each tile has
eight pixels of neighboring input on each available side. After the
first iteration Rust can skip tiles far enough from every changed
pixel. Repairs use the cumulative mask after all tiles finish. The
reference package still handles unsupported requests.

## Reproduce the checks

From the project root, the following commands rebuild the report and
check every archived observation, timing, dispatch and source digest.
The Git check requires the measured commit in the local history. Omit
`--git` with a shallow clone. The measurements came from
[four public jobs](https://github.com/BowangLan/rastropy/actions/runs/50266608249).

```sh
study=docs/benchmarks/development326
export PYTHONPATH="$PWD"
uv run --locked --python 3.12 python -B "$study/verify.py" --git
uv run --locked --python 3.12 python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --python 3.12 python -B "$study/panel.py" | cmp - "$study/compare.html"
uv run --locked --python 3.12 python -B -m scripts.ccd_charts --check
```

For live comparisons on Linux x86-64, prepare the two inputs using
the [workflow](../../../.github/workflows/ccd-lacosmic.yml). Set
`GUIDE` to the pinned reduction_toolbox.rst and `FRAME` to the
extracted ccd.043.0.fits. Use the consumer environment below.

```sh
consumer=docs/benchmarks/development267/consumer
uv sync --locked --python 3.12.16 --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B -m pytest -q tests/test_ccdproc_detector.py
"$consumer/.venv/bin/python" -B "$study/replay.py" "$GUIDE" "$FRAME" > local-detector.json
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
out=$(mktemp -d)
taskset -c "$cpu" "$consumer/.venv/bin/python" -B "$study/run.py" "$out" guide "$GUIDE"
for size in medium large super; do
  taskset -c "$cpu" "$consumer/.venv/bin/python" -B "$study/run.py" "$out" "$size" "$FRAME"
done
```

The [upstream runner](upstream.py) accepts `stock` or `rust`, then
`ccdproc` or `astroscrappy`. Locally all 29 CCDProc cosmic-ray tests
passed in both configurations. Eleven calls used the fused detector,
with 21 iterations. The Astro-SCRAPPY suite had 25 passes and the same
one unexpected pass in both modes. Those tests bypassed the wrapper
and used 115 accelerated filters in the scoped run. The separate
[public API tests](../../../tests/test_ccdproc_detector.py) include
its 1,001 × 1,001 injected scene and assert that fusion actually ran.
