# HI4PI cube and Small Magellanic Cloud maps

This benchmark has two independent scientific comparisons derived from
[Learn Astropy](https://learn.astropy.org/tutorials/FITS-cubes.html).
The [pinned notebook](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb)
matches Git blob `88c94516d0ad7c6ca108e089730a08fba5fc3f56`.
The locked environment uses the [spectral-cube 0.7.0 release](https://github.com/radio-astro-tools/spectral-cube/tree/1882ac2addaf2786b800654b0c319eb268be82db)
selected in the public workflow survey in place of an unpinned Git dependency.

* **H I only** runs the tutorial through its position–velocity plot.
  It includes reading 10,125,000 voxels, two quicklooks, world coordinate
  slices, spatial and velocity selection, both moments, column density,
  WCS overlay, contours and rendering. Cell 3 becomes a local path to the
  [HI4PI](https://doi.org/10.1051/0004-6361/201629178) data, verified
  against the [Astropy repository](https://github.com/astropy/astropy-data/blob/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits)
  and [Astropy web mirror](https://www.astropy.org/astropy-data/tutorials/FITS-cubes/reduced_TAN_C14.fits).
* **H I with HHLI** starts again with the same cube. After cell 28,
  it opens a [NASA/IPAC Herschel High Level Images map](https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits)
  and executes the plotting and reprojection cells from 43 onward.
  Inputs include 5,153,387 additional image pixels. Both programs
  use the same original NumPy, SpectralCube and Reproject algorithms.
  This is a separate input variant for parity and cost measurement.

## Limits of the map substitution

The live ESASky query for SMC, radius one degree, returned 28 Herschel rows.
The notebook's exact filter selected five observations in the following order.

```text
1342198590   1342205055   1342198565   1342198566   1342205092
```

At collection time the first URL redirected to the ESA maintenance page
over both HTTP and HTTPS. NASA's [Herschel Data Search](https://irsa.ipac.caltech.edu/applications/Herschel/IRSA_Herschel.html)
also directs archive retrieval to ESA. The [IRSA HHLI service](https://irsa.ipac.caltech.edu/data/Herschel/HHLI/overview.html)
offers a calibrated 350 µm map. Its FITS header includes the five IDs
and 1342205054. The image HDU matches the tutorial's dimensions, CRVAL
and CRPIX. Its `25pmp` calibration in Jy/beam differs from the rendered
tutorial's `25pxmp` product. Pixel equivalence to the original ESA product
is unresolved. Keep the map's own units. The unchanged tutorial plot
limits can clip the display. This run cannot validate the original
science interpretation, online query ordering or five downloads.

## Reproduce locally

From the repository root on Linux, choose an available CPU and run the
following. All three source digests are checked before execution and after
the final observation. Network transfer, locking, imports, input digests,
observation hashing, closing figures and garbage collection are outside
the measured intervals.

```bash
set -eu
project=docs/benchmarks/development264/radio
out=$(mktemp -d)
cpu=0
url=https://raw.githubusercontent.com
curl -fLsS "$url/astropy-learn/tutorial--FITS-cubes/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb" -o "$out/cube-original.ipynb"
curl -fLsS "$url/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits" -o "$out/hi4pi.fits"
curl -fLsS "https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits" -o "$out/hhli.fits"
uv sync --locked --project "$project" --python 3.12
uv sync --locked --python 3.12
uv run --locked --no-sync maturin build --release --locked \
    --out "$out/wheels" --interpreter "$PWD/.venv/bin/python"
uv pip install --no-deps --target "$out/package" "$out"/wheels/*.whl
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 MPLBACKEND=Agg TZ=UTC SOURCE_DATE_EPOCH=1483228800
unset PYTHONPATH
run_radio() {
    taskset -c "$cpu" uv run --offline --locked --no-sync --project "$project" \
        python -B "$project/replay.py" "$out" "$out/radio-$1-$2.json" --backend "$1"
}
run_radio stock a
export PYTHONPATH="$out/package"
run_radio scoped a
run_radio scoped b
unset PYTHONPATH
run_radio stock b
uv run --locked --no-sync python -B "$project/compare.py" "$out"
```

Each fresh process runs both cases four times, alternating their order.
Iteration zero captures first use. Timings include scope entry, dispatch
auditing, FITS reads, analysis, Agg draws and scope exit. The scoped arm
uses the original Astropy imports with explicit FITS, geometry, quantity,
spectral and frame-copy scopes. Identity of a result in these observations
does not establish branch coverage. Check actual dispatch counts.

The comparison checks cube and map bytes and layout, masks, units, WCS
serialization, in-place replacement and sharing of infrared pixels,
reprojected data and footprint, file closure, plot pixels, print-output
digests and warning categories and text. These are empirical observations.
They omit private artist state, the complete WCS object graph, traceback
locations and interactive notebook display behavior. Hash equality assumes
collision resistance. A generated figure on another system can reflect fonts
or renderer versions. Compare each fresh environment against its own stock arm.

## Observations on the release build of 10a5643

Compare the [first stock](../raw/radio-stock-a.json),
[first scoped](../raw/radio-scoped-a.json),
[second scoped](../raw/radio-scoped-b.json) and
[second stock](../raw/radio-stock-b.json) records in run order.
The measurements used one pinned logical CPU per process with single-thread
BLAS settings. The wheel suite and the lensing replay ran on other CPUs on the
same host. These are exploratory timings with shared memory and CPU resources.

| Case | Matched records | Median stock | Median scoped | Median paired ratio | Paired range |
|---|---:|---:|---:|---:|---:|
| H I | 16 | 1.570 s | 1.165 s | 1.332× | 0.879–1.623× |
| H I with HHLI | 16 | 14.962 s | 14.816 s | 1.003× | 0.705–1.194× |

Ratios pair the same post-warmup iteration, variant and worker label.
Each case has six pairs in two process pairs. Repeated observations within
a worker are correlated. There is no independent population confidence
interval. The H I case made 73 Rust Quantity stack calls and 53 Rust FITS
header calls per run. With HHLI these counts reached 151 and 71. The nine
and 21 warnings respectively matched by category, order and text. The
H I cube had 8,572,500 finite values. The angular coordinates, velocity
slab, maps, derived column densities and plots matched within each case.

All science comparisons here use the [implementation tested](https://github.com/BowangLan/rastropy/commit/10a5643760f2e29557b7e2caec7b608614c3ad06).
Run `python -B -S docs/benchmarks/development264/radio/compare.py docs/benchmarks/development264/raw`
to check the published observations with Python 3.12. The checker
validates evidence consistency. Re-executing the notebook separately
tests the installed software.
