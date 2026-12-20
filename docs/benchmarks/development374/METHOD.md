# Opening one file or locating each image separately

A [survey of public examples](../development368/README.md) found
`fits.open` in 106 of 313 distinct code notebooks, more than any other
Astropy call measured there. [Rechecking the argument lists](forms.py)
gives [386 call sites](forms.json). Of those, 325 have one positional
argument alone, six add only `memmap` and 49 specify `mode` by keyword.
Those modes include 28 updates, one append, three `denywrite` and 17
`readonly`. Source code alone cannot tell us the HDUs, storage, actual
execution frequencies or how many calls we can accelerate.

## Motivation and inputs

[Astropy describes](https://docs.astropy.org/en/stable/io/fits/api/files.html)
on-demand HDU discovery and memory mapping. The
[ACS/WFC example](https://spacetelescope.github.io/hst_notebooks/notebooks/ACS/acs_cte_forward_model/acs_cte_forward_model_example.html)
uses both ways of reading an image on `jd0q14ctq_flc.fits`. The
[MAST example](https://spacetelescope.github.io/mast_notebooks/notebooks/TESS/beginner_how_to_use_ffi/beginner_how_to_use_ffi.html)
selects extension 1 of a TESS full-frame image. The
[JWST science product descriptions](https://jwst-pipeline.readthedocs.io/en/3.0.0/jwst/data_products/science_products.html)
motivate the science, error, quality and variance selections.
[Learn Astropy](https://learn.astropy.org/tutorials/FITS-images.html)
provides examples of an image read and a stack. This benchmark times
specific operations inspired by these sources. None is a complete
notebook, calibrated pipeline or population sample.

Reuse the [33 archived files](../development373/files.json) totaling
591,379,200 bytes. See [provenance and acknowledgments](../development373/METHOD.md#inputs-and-credit)
for the DSS and M13 tutorial data, NASA/ESA Hubble ACS programs 13655
and 14402, JWST program 1128 observation 006 and NASA TESS sector 1.
No astronomical data files are committed.

## What each clock covers

Run the [same image script](../../../examples/fits_open_images.py)
on the [same tasks](tasks.py) in all five modes. Use explicit numeric
extension indices and the same path order.

| Worker | Application call | Scope around one invocation |
| --- | --- | --- |
| `stock` | Astropy `fits.open` once per file | None |
| `prior` | `fits.open` once per file | `rt.accelerate_fits()` for cards and eligible unsigned conversions |
| `current` | `fits.open` once per file | [`rt.accelerate_fits_open()`](PROOF.md) for lazy image HDUs and headers |
| `single` | Astropy `fits.getdata` once per selected plane | None |
| `direct` | `fits.getdata` once per selected plane | [`rt.accelerate_fits_getdata()`](../development373/PROOF.md) for direct image lookups |

Both reference workers run without importing Rastropy. Compare `stock`
to `current` and `single` to `direct` for the two same-call speedups.
Compare `stock` to `single` or `current` to `direct` to test changing the
call pattern. Opening once may share a mapping between disjoint images.
Repeated calls have their own mappings and give independent objects.
The tasks require the same outputs with each method's own storage rules.

| Task | Files and work per invocation | Pixels touched inside the timer |
| --- | --- | --- |
| `horse` | Horsehead primary, index 0 | Map |
| `hst_first` | First science image in two ACS files, index 1 | Map |
| `chips` | Both science chips of one WFC exposure, indices 1 and 4 | Map |
| `wfc` | Both SCI, ERR and DQ triplets, indices 1–6 | Map |
| `jwst_first`, `jwst_pair` | Science or science and error, indices 1 or 1–2, in 15 NRS2 files | Map |
| `jwst_five` | SCI, ERR, DQ, VAR_POISSON, VAR_RNOISE in all 15, indices 1–5 | Map four and convert the entire DQ plane |
| `jwst_headers` | Science with editable header from all 15, index 1 | Map |
| `tess_first`, `tess_headers` | Science in ten full-frame files, index 1, alone or with header | Map |
| `tess_copy` | Same ten science images with `memmap=False` | Copy 177,544,320 bytes |
| `flags` | Count pixels with flag 256 in extension 3 of each ACS file | Scan both planes |
| `crop` | Slice `[1007:1071, 1036:1100]` in the ten TESS images, stack and write a FITS cube | Read the windows |
| `m13` | Five scaled primary images, index 0 | Convert all pixels |
| `stack` | Same M13 images, add in order in binary64 and write a FITS sum | Convert and add all pixels |

A mapped read can defer most pixel access. Include closing the files and
creating, writing and closing any new output. No durable flush is required.
M13 is a deliberate fallback comparison for both specialized scopes.
The direct reader also delegates the scaled JWST quality image. No source
data download, plotting or calibration is timed.

## Checks fixed before hosted timing

Use local trials for protocol checks and one complete
[hosted run](../../../.github/workflows/fits-open.yml) for publication.
Stop on a mismatch. Retain partial measurements separately. No
outcome-based retries or removed rounds. The [driver](measure.sh) tracks
51 source inputs, pinned package versions, environment, reference module
hashes and one release wheel and native binary. Check all input sizes
and SHA-256 digests before and after, and sizes plus prefixes of up to
32 blocks at each worker's start and after each task.

A [limited independent reader](oracle.py) derives [answers](reference.json)
directly from the bytes with Python and NumPy, without either library.
Reuse the [single-image calculations](../development373/oracle.py), count
flags from the high byte (0 and 6,349) and add M13 frames exactly in
int32 before casting. For JWST DQ widen the signed integers and add
2³¹ before converting to uint32. Construct complete expected FITS files
including the headers and padding.

[Check all 75 task and mode combinations](field_check.py) before timing.
[After each invocation](outcome.py), check the full image digests, dtypes,
shapes, strides, ownership, offsets, mapping lengths and sharing as
applicable, requested header state and serialization, flag counts or the
complete export hashes and sizes (167,040 and 11,586,240 bytes). Require
clean stdout, no warnings, restored bindings and no extra output file.
The full checks warm mapped file contents. All results concern warm local
storage.

## Timing and uncertainty

Use uv, CPython 3.12.16, NumPy 2.5.5, Astropy 7.2.4 and one logical CPU.
Start ten [persistent processes](run.py) per task, two per method.
Only one worker is timed at a time. First run one warm-up visit per
worker and check its exact dispatch counts. Disable auditing for all
timed visits. Batch three invocations per visit for `horse` and two
for `hst_first`, `chips` and `wfc`. Each other visit has one invocation.
Include scope entry and exit each time, and sum nanoseconds per visit.
Exclude process startup, imports, path selection, redirection, explicit
collection, communication, checks, releasing returned arrays and deleting
output files. Peak RSS includes startup and checks.

Use the [balanced schedule](study.py) with seed 3,742,026 plus the
zero-based task index. In each of five blocks, shuffle the worker labels
and the order of the ten cyclic shifts of `0 1 9 2 8 3 7 4 6 5`. Every
worker occupies each position once and each ordered pair of distinct
workers is adjacent once within rows of that block. Keep all 50 rounds.

* Timing covers 7,500 visits, 10,000 invocations, 36,900 opens and
  42,000 separate image calls for 105,000 requested image planes.
* Warm-up covers 150 visits, 200 invocations, 738 opens and 840 separate
  image calls for 2,100 planes. These counts refer to application calls.
  Opens inside Astropy convenience functions are internal work.

Display each first worker's median elapsed time per invocation. Compare
all ten pairs in the table's order. Divide the first method's elapsed time
by the second's **in the same round** and take the median. Ratios above
one favor the second method. Also divide each worker by its own repeat.
Use the 2.5th and 97.5th percentiles of 10,000 paired bootstrap medians
with `np.random.default_rng(3742026)` reset per task. Share resampled
indices across comparisons in each task.

Withhold the ratio unless **both** repeat intervals fall wholly within
0.95–1.05. Keep the times and repeat checks visible. Label a gain only
above 1.05 with the lower bound above 1, a slowdown only below 0.95 with
the upper bound below 1. Other eligible comparisons are inconclusive.
Count 100× only if the lower limit reaches 100. These are within-run
intervals without multiple-comparison adjustment. Results on other
hardware, storage and input distributions may differ.

## Reproduce

Use Linux with uv, Rust, curl, unzip and taskset in a clean checkout of
the measured revision. To reuse downloaded files, set `FITS_OPEN_IMAGES`
to their directory. Otherwise allow for 591 MB of inputs plus the build,
tools, outputs and environment.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development374/measure.sh "$out/measurement"
ls "$out/measurement/records"
```

To reproduce the separate notebook argument list counts, download the
pinned public blobs. No notebook is executed.

```bash
uv sync --locked --python 3.12
cache=$(mktemp -d)
uv run --locked --no-sync python -W ignore::SyntaxWarning -m docs.benchmarks.development368.collect "$cache" --fetch
uv run --locked --no-sync python -W ignore::SyntaxWarning -m docs.benchmarks.development374.forms "$cache" | cmp - docs/benchmarks/development374/forms.json
```
