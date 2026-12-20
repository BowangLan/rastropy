# How much time does each image read save?

Separate opening an image, using the pixels and writing a result.
The [public code survey](../development368/REPORT.md) counted 214 static
`fits.getdata` calls in 53 notebooks, including 41 from HST, nine from
MAST, two from Learn Astropy and one from JWST. These are reasons to
test the API. They give no population weights or estimates of how
often a call reads a simple image.

The [example](../../../examples/fits_image_reads.py) adapts individual
operations from [Learn Astropy's FITS images](https://learn.astropy.org/tutorials/FITS-images.html)
and [header tutorial](https://learn.astropy.org/tutorials/FITS-header.html),
the HST [ACS/SBC dark analysis](https://spacetelescope.github.io/hst_notebooks/notebooks/ACS/acs_sbc_dark_analysis/acs_sbc_dark_analysis.html)
and [ACS/WFC forward model](https://spacetelescope.github.io/hst_notebooks/notebooks/ACS/acs_cte_forward_model/acs_cte_forward_model_example.html).
The other detector tasks use the same public functions. The study
times these operations only. It excludes downloading, plotting, sky
registration and model fitting. No complete notebook earns a speedup
from these tests.

## Tasks and baselines

Run all [15 tasks](tasks.py) in their declared order. Use fresh
`fits.getdata` calls with the same arguments and input order in each
mode. Include the full collection of files in each invocation.

| Task | Work in one invocation | Pixel access inside the timer |
| --- | --- | --- |
| `horse` | One Horsehead primary image, default arguments | Map |
| `hst`, `hst_first` | Two Hubble science images, default or `ext=1` | Map |
| `chips` | Both science detectors, `ext=1` and `ext=4` on one ACS/WFC file | Map |
| `jwst`, `jwst_first`, `jwst_headers` | 15 JWST images, default, `ext=1` or `ext=1, header=True` | Map |
| `tess`, `tess_first`, `tess_headers` | Same choices on ten TESS images | Map |
| `tess_copy` | Ten TESS images with `ext=1, memmap=False` | Copy all 177,544,320 bytes of pixel arrays |
| `flags` | Two Hubble quality planes, `ext=3` | Count every pixel with bit 256 set |
| `crop` | Ten TESS images, `ext=1` | Slice `[1007:1071, 1036:1100]`, stack and write a 10 × 64 × 64 FITS cube |
| `m13` | Five scaled M13 primary images | Read and convert the whole images |
| `stack` | Same five images, in filename order | Convert, add into a float64 array and write the FITS sum |

A map can leave pixels untouched until later. The default with an empty
primary requires checking the whole HDU list. A specified index allows
stopping early. Compare the same choice across implementations. Include
each output file's creation, write and close. Use a fresh local name.
Do not require a disk flush. Use warm local files for every task.

* **Stock** uses the ordinary Astropy module and never imports Rastropy
  in the timing worker.
* **Prior** wraps each invocation in `rt.accelerate_fits()`. Astropy
  still finds the HDUs. Rust splits header cards and also converts M13
  unsigned integer pixels on a private read buffer.
* **Current** wraps each invocation in `rt.accelerate_fits_getdata()`.
  Rust locates unscaled planes and Astropy handles the mapping or copy.
  M13 is a predeclared control. Current delegates all five scaled reads
  to Astropy, including in the add-and-write task. See [scope limits](PROOF.md).

## Inputs and credit

The [manifest](files.json) records lengths, filenames and digests for
33 files (591,379,200 bytes). The [downloader](inputs.py) checks all
files. No input images are committed.

* [Astropy's archived tutorial collection](https://github.com/astropy/astropy-data/tree/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images)
  supplies `HorseHead.fits` from the Digitized Sky Survey (STScI/MAST,
  UK Schmidt plate, AAO/ROE) and `M13_blue_0001.fits` through
  `M13_blue_0005.fits` from the blue-channel stacking example.
* The [Mikulski Archive for Space Telescopes](https://archive.stsci.edu/publishing/mission-acknowledgements)
  provides NASA/ESA Hubble ACS data. Use `jcmc11ctq_flt.fits` (SBC,
  IRASF10594+3818, 2015-04-13, GO 13655, PI Hayes) and
  `jd0q14ctq_flc.fits` (WFC, NGC104-WFC, 2016-03-04, GO 14402, PI Coe).
* Use the same 15 JWST NRS2 exposures from program 1128, observation 006,
  and ten consecutive NASA TESS calibrated full-frame images from
  sector 1, camera 4, CCD 3 on day 206 of 2018 as in the
  [file summary study](../development372/METHOD.md#inputs-and-credit).

## Fixed before hosted timing

Use local trials for protocol checks. Use the complete [hosted run](../../../.github/workflows/fits-getdata.yml)
for publication. Stop on a mismatch, keep any partial evidence separate
and do no outcome-based retries. Verify all input bytes before and after,
lengths and prefixes of up to 32 blocks at worker startup and after
each task, and identities of the environment, wheel, native binary,
reference modules, scripts and participating sources.

A [limited independent reader](oracle.py) derives [frozen answers](reference.json)
directly from the files with Python and NumPy. It never imports Astropy
or Rastropy. Compute the flags from the high byte (counts 0 and 6,349).
Add the M13 pixels exactly in int32 before casting. Construct both expected
output files including headers and padding. [Check all three modes](field_check.py)
before timing. [After every invocation](outcome.py) check fresh results,
shape, dtype, strides, ownership, base chain, mapping offset and length,
entire pixel hashes, header laziness, counts and serialization when
requested, flag counts or entire export hashes and lengths (167,040
and 11,586,240 bytes). Check warnings, stdout, binding restoration and
unexpected outputs. Post-timer full-array checks warm mapped data.

The [driver](measure.sh) uses uv, CPython 3.12.16, NumPy 2.5.5, Astropy
7.2.4, a release wheel and a single logical CPU. Start six [persistent
workers](run.py) per task, two per mode, one active at a time. Each
worker first runs one audited warm-up visit. Require the declared card
counts and unsigned conversions for Prior and the declared direct or
delegated reads for Current. Disable dispatch auditing during timing.
Batch three complete invocations per visit for `horse`, two for `hst`,
`hst_first` and `chips`, and one otherwise. Time each invocation with
scope entry and exit. Sum nanoseconds within a visit. Exclude startup,
imports, path selection, redirection, explicit collection before a visit,
communication, verification, release of returned arrays and output removal.

The [schedule](study.py) has eight shuffled blocks of six rounds.
Use all cyclic shifts of `0 1 5 2 4 3` with randomized labels and round
order. Each worker occupies every position once per block. Each ordered
pair of distinct workers occurs once in adjacent positions within rows
of that block. Use seed 3,732,026 plus zero-based task index. Keep all
48 rounds per task. This gives 4,320 timed visits, 5,760 invocations and
35,136 image calls plus 90 warm-up visits, 120 invocations and 732 calls.

## Reading the comparisons

Display each first worker's median elapsed time per complete invocation.
Divide the two first-worker times **within each round**, then take the
median ratio. Compare Stock to Current, Stock to Prior and Prior to
Current. Higher than one favors the second implementation.

Use the 2.5th and 97.5th percentiles of 10,000 paired round bootstrap
medians. Generate indices with `np.random.default_rng(3732026)` separately
for each task and reuse them for its comparisons. For each mode also
divide its first worker by the independent repeat. Withhold a comparison
unless both repeat intervals fit entirely inside 0.95–1.05. Show the
individual times and repeat checks even if the ratio is withheld.
Label a gain only if the median exceeds 1.05 and the lower limit
exceeds 1. Label a slowdown only below 0.95 with the upper limit below
1. Other qualified results are inconclusive. Count 100× only if the
lower limit reaches 100. Intervals reflect within-run variation without
correction for multiple comparisons. They do not predict performance
on other machines, storage or files. Peak RSS includes imports and checks.

## Reproduce

Use Linux with uv, Rust, curl, taskset and unzip. Start in a clean
checkout of the measured revision. To reuse all 33 pinned files, set
`FITS_IMAGES` to their directory. Otherwise allow space for the
591 MB download plus build and environment files.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development373/measure.sh "$out/measurement"
ls "$out/measurement/records"
```
