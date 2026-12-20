# Reading unsigned CCD images and quality flags

The [notebook survey](../development368/REPORT.md) counted 214
`fits.getdata` sites across 53 notebooks. The [earlier image study](../development373/README.md)
found that its fast path delegated the five M13 primary images to
Astropy. The [multi-extension study](../development374/README.md)
found the same gap on the quality plane of each JWST exposure.
This comparison asks how much direct unsigned decoding helps there,
including work after the arrays have been returned. Source frequencies
alone cannot identify how often these images occur in astronomy.

## Observations and tasks

Use [44 checked files](reference.json) totaling 467,452,800 bytes.
Measure fresh reads of local files with warm filesystem caches. Leave
downloads, sky alignment, clipping, overscan correction and calibration
outside these operations.

| Observations | Work in one invocation | Pixels |
|---|---|---:|
| M13, five 16-bit blue exposures | `m13` reads all primary images, `m13_copy` requests `memmap=False` and `m13_headers` adds `header=True` to the default read | 7,238,400 |
| Same M13 sequence | `stack` sums the images in order into a float64 array and writes a new FITS file | 7,238,400 |
| JWST NIRSpec, 15 exposures | `jwst` reads 32-bit quality flags with `ext=3`, `jwst_copy` disables mapping and `jwst_headers` includes the headers | 1,966,080 |
| Same JWST quality planes | `flags` counts all pixels with the `DO_NOT_USE` bit per exposure, including pixels with additional flags | 1,966,080 |
| Same JWST files | `jwst_five` calls `getdata` once per extension, 1 through 5 in each file. Four planes can stay mapped and only DQ needs decoding | 9,830,400 |
| Palomar VV124 science exposure | `vv124` reads the primary image | 8,586,240 |
| Palomar, six biases | `bias6` reads the six arrays and `bias6_copy` disables mapping | 51,517,440 |
| Same six biases | `mean6` computes their pixelwise mean in float64 and writes a new FITS file | 51,517,440 |
| Palomar, all 24 exposures | `all24` reads all primary images, `all24_copy` disables mapping and `qc24` reports the minimum, maximum and mean separately for each frame | 206,069,760 |

Sources and credit

* [Learn Astropy’s FITS tutorial](https://learn.astropy.org/tutorials/FITS-images.html)
  motivates the M13 reads and unregistered sum. See the
  [pinned image manifest](../development373/files.json) and
  [credits](../development373/METHOD.md#inputs-and-credit) for M13
  and JWST program 1128 observation 006.
* The JWST pipeline describes the [science products](https://jwst-pipeline.readthedocs.io/en/3.0.0/jwst/data_products/science_products.html)
  and [flag values](https://jwst-pipeline.readthedocs.io/en/stable/jwst/references_general/references_general.html).
  Check the extension layout before using this selection on other files.
* [Erik Tollerud and Matthew Craig, 2019](https://doi.org/10.5281/zenodo.3254683)
  supplied the [24 Palomar Large Format Camera frames](../development296/frames.json)
  under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use
  chip zero of each image, including biases, darks, flats and science
  frames. Only the six biases go into the mean. The
  [CCDProc combination guide](https://docs.astropy.org/projects/ccdproc/en/stable/image_combination.html)
  provides context for averaging like frames. We time the simple
  [NumPy reduction](../../../examples/unsigned_fits.py) here.

## What changes between methods

Run the same [read and sum](../../../examples/fits_image_reads.py),
[multi-plane](../../../examples/fits_open_images.py) and
[detector](../../../examples/unsigned_fits.py) functions in every arm.
Paths and arguments stay fixed. No arrays or headers are cached between
invocations. Default and nonmapped reads of these unsigned planes both
return owned, writable native-endian arrays. Explicit `memmap=True` on a
scaled image raises a [tested Astropy error](PROOF.md) and is excluded
from successful read timings.

| Mode | Public call context | Path |
|---|---|---|
| `stock` | Plain Astropy 7.2.4 | Worker never imports Rastropy |
| `prior` | `rt.accelerate_fits()` | Keep the Astropy HDU machinery and accelerate header cards and scaling |
| `plain` | `rt.accelerate_fits_getdata()` | Accelerate unscaled arrays and delegate the unsigned planes |
| `current` | `rt.accelerate_fits_getdata(unsigned=True)` | Locate both kinds directly and decode the unsigned words in Rust |

The primary ratio is stock elapsed time divided by current elapsed time.
Report all six pairings in table order, including comparisons against
the older general FITS scope. For different call patterns see the
[separate one-open study](../development374/README.md). Do not combine
times between studies or count these as full project speedups.

## Correctness checks

The [oracle](oracle.py) reads verified bytes without either application
library. It sign-extends words into wider integers and adds the header
offset. It counts the low flag bits directly in stored bytes and derives
the extrema from histograms. Integer totals for a pixel across six
16-bit exposures fit in 32 bits. A full detector sum fits within 53 bits.
The expected means use binary64 division. The oracle assembles complete
FITS exports including big-endian data and padding. The M13 output and
mixed JWST mappings also have [earlier reference records](../development374/reference.json).

[Check every call](outcome.py) outside its timer. Verify types and values,
shape, strides, flags, independent ownership or exact mapping offsets,
lazy header state, serialized cards and full file hashes as applicable.
Require no warnings or unexpected stdout and check restored bindings.
Compare the input and output references before and after the experiment.
Audit the precise [backend counts](study.py) in separate warm-ups and
keep auditing off for measured calls. Abort on mismatch. The checks
are empirical. [Scope and proof limits](PROOF.md) apply.

## Timing and interpretation

Use uv, CPython 3.12.16, NumPy 2.5.5, a release wheel and a single
logical CPU. Run two independent persistent processes per method
for each task. Execute visits serially. One warm-up visit per worker
precedes six randomized blocks of eight rounds. In a block shuffle
the worker labels and rows of the eight cyclic shifts of
`0 1 7 2 6 3 5 4`. Use seed 3,762,026 plus the zero-based task index.
Every worker occupies each position and immediately precedes every other
worker once within rows per block. Keep all rounds.

A visit has two independently clocked invocations for `m13`, `m13_copy`,
`m13_headers` and `vv124`, one otherwise. Include entry and exit of the
context, the [whole task](tasks.py) and any output file creation and
close. No explicit disk flush. Sum elapsed and process CPU nanoseconds
within each visit. Exclude process startup, imports, communication,
selection of input paths, explicit garbage collection, validation,
release of returned arrays and removal of output files. Peak RSS
includes startup and validation. The design has 6,144 timed visits,
7,680 invocations and 100,608 requested planes. Warm-ups add 128 visits,
160 invocations and 2,096 planes.

Display each first worker’s median time per invocation. Estimate each
ratio as the median of the 48 paired elapsed time ratios. These can
differ from divisions of the displayed medians. Use the 2.5th and
97.5th percentiles of 10,000 resampled medians, sharing row indices
from `np.random.default_rng(3762026)` reset per task. Do the same
for each worker divided by its repeat. Withhold a comparison unless
both repeat intervals lie entirely within 0.95–1.05. Show the times
and repeat checks even then. A gain requires a ratio above 1.05 with
a lower bound above 1. A slowdown needs a ratio below 0.95 with an
upper bound below 1. Other eligible estimates are inconclusive.
Require a lower bound of at least 100 for 100×. These intervals cover
within-run variation without multiple-comparison adjustment. Other
machines, versions, storage and exposure mixes may give different results.

## Reproduce

Use Linux x86-64 with uv, Rust, curl, unzip and taskset in a clean
checkout. Allow several GiB for input files, the detector archive,
builds and trial exports. Set `FITS_IMAGES` to a directory containing
the M13 and JWST files, `LFC_FRAMES` to the extracted chip-zero
directory or `LFC_ARCHIVE` to its original archive to reuse local data.
Absent files are downloaded when no directory is supplied. The script
checks the manifests and requires a fresh output directory.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development376/measure.sh "$out/unsigned"
```

Find one JSON file per task in `$out/unsigned/records`. Keep each run
separate, including failed and unstable comparisons.
