# One image, one stack or a sheet of previews

Measure the change in `ZScaleInterval.get_limits`, then measure how much
the same change saves from opening FITS files to closing a PNG. Fitting
once across a stack and fitting each frame separately answer different
questions. Always hold the number of fits fixed across competitors.

## Why these tasks

The [notebook survey](../development368/README.md) found 19 calls in
16 distinct notebooks. A [second pass](forms.py) on the pinned source
blobs identified [16 defaults and three explicit contrasts](forms.json).
See the [Hubble WFC3 example](https://spacetelescope.github.io/hst_notebooks/notebooks/WFC3/uvis_pam_corrections/WFC3_UVIS_Pixel_Area_Map_Corrections_for_Subarrays.html),
[GALEX mosaic](https://spacetelescope.github.io/mast_notebooks/notebooks/GALEX/mis_mosaic/mis_mosaic.html)
and [Astropy ZScale API](https://docs.astropy.org/en/stable/api/astropy.visualization.ZScaleInterval.html).
These calls motivate the parameters. We do not time the full notebooks or
infer population frequencies from the number of examples.

The [task list](tasks.py) fixes file order, dimensions via the input hashes,
mask, contrast and number of fits. Use the default budget of 1,000 and
contrast 0.25 except where specified. One exposure uses a 2D array.
Multiple exposures use a contiguous cube. Shared cuts let matching exposures
use a common count-to-gray mapping. With separate cuts each frame can show
more detail but loses that direct comparison.

| In memory | Data and choice | Pixels | Fits per invocation |
|---|---|---:|---:|
| `horse` | Horsehead Nebula, signed integer | 795,663 | 1 |
| `vv124` | One Palomar science frame | 8,586,240 | 1 |
| `flat3` | Three Palomar g-band flats | 25,758,720 | 1 |
| `dark3` | Three 300-second Palomar darks | 25,758,720 | 1 |
| `bias6`, `each6` | Six Palomar biases | 51,517,440 | 1 or 6 |
| `all24`, `each24` | All 24 Palomar frames | 206,069,760 | 1 or 24 |
| `hst` | Hubble ACS/WFC extension 1 | 8,388,608 | 1 |
| `hst_masked` | Same field, mask nonzero extension 3 flags, contrast 0.1 | 8,388,608 | 1 |
| `tess` | One TESS full frame, extension 1, contrast 0.2 | 4,438,608 | 1 |
| `tess_cube` | Ten TESS frames, contrast 0.4 | 44,386,080 | 1 |

The mixed 24-frame set includes biases, darks, flats and science exposures.
**One range across all 24 is a stress test.** It can suppress most of the
visible structure in some frames. Neither the cuts nor the thumbnails
are photometric calibration. A common range for the six biases is a more
practical comparison.

The six `sheet_` jobs use VV124, the biases both ways, the mixed set both
ways and the ten TESS exposures with a shared range. Each calls the
[example](../../../examples/zscale_sheet.py) on warm local files, reads
every exposure with `fits.getdata(..., memmap=False)`, assembles a new
cube, fits the requested ranges, linearly maps every eighth pixel along
each axis and writes a fresh grayscale PNG. The timer includes creation
and close without an explicit disk flush. Report one whole invocation per
job. Never compare a prepared array time to a file job as a speedup.

## Sources and independent checks

The [record](reference.json) fixes 36 input files (937,762,560 bytes),
pixel hashes and selected ranks. No archive or raw exposure is committed.

* [Erik Tollerud and Matthew Craig, 2019](https://doi.org/10.5281/zenodo.3254683),
  CC BY 4.0, supplied the 24 chip-zero Palomar Large Format Camera frames.
  [Verify the archive before extraction](../development296/detectors.py).
  Read `ccd.043` for VV124, `014`–`016` for flats, `darks/013`–`015` for
  darks and `001`–`006` for biases. All have the `.0.fits` suffix.
* [Astropy's tutorial archive](https://github.com/astropy/astropy-data/tree/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images)
  supplies the Digitized Sky Survey Horsehead image (STScI/MAST, UK Schmidt,
  AAO/ROE). [MAST](https://archive.stsci.edu/publishing/mission-acknowledgements)
  supplies the NASA/ESA Hubble NGC104-WFC exposure `jd0q14ctq_flc.fits`
  (GO 14402, PI Coe, 2016-03-04). Use ten consecutive NASA TESS sector 1
  images from camera 4, CCD 3, day 206 of 2018. See the [cross-mission
  archive references](../development373/METHOD.md#inputs-and-credit).

Before timing, the [oracle](oracle.py) reads raw big-endian FITS words and
decodes the Palomar offsets without a FITS library. It obtains eligible
pixel positions with NumPy and indexes the requested ranks directly.
Check the ordered sample words against [the Rust sampler and Astropy's
original strides](field_check.py). Compare stock Astropy's fit on the
whole image against its fit on those raw samples on the measurement host.
Record both limits' exact scalar types, dtypes, bits and values. Compute
an independent raster with explicit placement, blank tiles and y reversal.
Pillow encodes both versions. Require the PNG file and decoded pixel hashes
to agree, including shape, length, dtype and mode. The [proof notes](PROOF.md)
explain what remains empirical.

## Implementations

| Mode | What one timer includes |
|---|---|
| `stock` | Unmodified Astropy. Its worker never imports Rastropy. |
| `manual` | A [Python rewrite](outcome.py) for these inputs. Skip filtering unmasked integers, check float finiteness and masks, compact only when necessary, then slice explicitly and give the sample to Astropy. No Rastropy import. |
| `current` | Original calls wrapped in `rt.accelerate_image_limits()`. Rust gathers the sample and Astropy fits it. |
| `prior` | Sheet jobs only. Use `rt.accelerate_fits()` for FITS headers and eligible unsigned reads with stock ZScale. |
| `combo` | Sheet jobs only. Nest the display scope inside the FITS scope. |

The main comparisons are `stock/current` for memory and `stock/combo` for
sheets. Include all pairwise comparisons, especially `manual/current` and
`prior/combo`. On integers simple slicing can be enough. Where both methods
avoid compacting the image, a large gain over stock does not imply a large
Rust advantage over the rewrite.

## Timing and decisions

Use a release wheel, CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and
Pillow 13.0.0. Pin every process to the same logical CPU with one thread
per numeric library. Start two persistent processes per method for each
task and call them one at a time. Preload verified read-only arrays for
the memory jobs. Verify package identities, class bindings, wheel, native
binary, sources and input hashes. Use one audited warm-up per worker.
Exclude imports, process startup, field checks, computation of reference
answers, forced collection, checking answers and deleting outputs.
Include scope entry and exit in every accelerated invocation. Check limits,
PNG hashes, stdout, warnings and restoration outside every timer. Reject
any mismatch. Keep every measured round. No automatic timing retries.

[The schedule](study.py) uses Python random seed 3752026 plus the task's
zero-based index. Each block uses all cyclic offsets of a balanced sequence,
with a fresh random treatment assignment and row shuffle. Each worker occupies
each position once and follows each other worker once per block. Use eight
six-worker blocks for each in-memory case (48 rounds) and four ten-worker
blocks per file job (40 rounds). Within a visit sum separately clocked calls
for Horsehead (16), VV124 (4), Hubble without a mask (2) and one TESS frame
(3). All other visits do one invocation. That gives 9,504 in-memory
invocations, 2,400 sheet jobs reading 28,400 frames and 31,168 total
fits across the two groups, excluding warm-ups and controls outside timing.

Report first-worker medians per invocation. For each pair take the median
of within-round elapsed ratios in the displayed order. For each method
also compare the first worker to its independent repeat. Use the 2.5th and
97.5th percentiles from 10,000 bootstrap medians resampling complete rounds
with `np.random.default_rng(3752026)` reset for each task. Withhold a
comparison if either repeat interval extends outside 0.95–1.05. Count a
gain above 1.05 with lower limit above one, a slowdown below 0.95 with
upper limit below one, otherwise mark inconclusive. Count a 100× result
only when the lower limit reaches 100. These are within-run intervals on
one host without multiple-comparison correction or an independence guarantee
for successive rounds. Keep CPU clocks and process high-water RSS as
diagnostics. RSS includes imports, input checks and validation.

## Reproduce

Use a clean Linux checkout of the timed revision, uv, Rust, curl, unzip,
taskset and room for about 938 MB of files, 1.4 GB of prepared arrays,
the archive and build products. Supply `FITS_IMAGES` and `LFC_FRAMES`
to reuse verified directories or set `LFC_ARCHIVE` to the archive path.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development375/measure.sh "$out/measurement"
ls "$out/measurement/records"
```

To repeat the notebook argument count, read the pinned Git blobs without
executing notebooks.

```bash
uv sync --locked --python 3.12
cache=$(mktemp -d)
uv run --locked --no-sync python -W ignore::SyntaxWarning -m docs.benchmarks.development368.collect "$cache" --fetch
uv run --locked --no-sync python -W ignore::SyntaxWarning -m docs.benchmarks.development375.forms "$cache" | cmp - docs/benchmarks/development375/forms.json
```
