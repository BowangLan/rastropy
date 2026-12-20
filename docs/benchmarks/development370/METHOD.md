# How fast can a Python program read editable FITS metadata?

The [public notebook survey](../development368/README.md) found
`fits.getheader` in 42 of 214 notebooks with a direct Astropy call.
The [STScI COS association tutorial](https://spacetelescope.github.io/hst_notebooks/notebooks/COS/AsnFile/AsnFile.html)
uses four calls per exposure. Our [example](../../../examples/fits_exposure_inventory.py)
keeps these reads and the association table. We also compare the cost of
returning the headers alone, and of using them to inspect a catalog.
These operations give no extra votes in the [ten-project benchmark](../../workflow-timings.md).

## Six tasks, four choices each

| Task | One complete timed call | Invocations per worker visit |
|---|---|---:|
| JWST | 15 NIRSpec rate files, 30 headers, 4,275 cards | 1 |
| HST | 8 COS segment-A raw exposures, 16 headers, 3,864 cards | 1 |
| Legacy Survey | The sweep and photo-z tables, 4 headers, 512 cards | 3 |
| SDSS | Two DR16 quasar catalogs, 4 headers, 589 cards | 3 |
| COS inventory | Read two association tables and return 8 exposure summaries | 1 |
| Catalog schemas | Find row counts, row widths and all 409 column names and formats in four tables | 1 |

The first four tasks return a fresh pair of editable headers for every
file, with the primary followed by the first extension. Complete files
occupy 5,268,703,680 bytes on disk. Across all 29 files, including both
association lists, their first two padded headers occupy **855,360 bytes**.
This is a warm, local metadata test. Only the association lists need
table data. No timing represents image decoding, reading billions of
bytes of rows, cold storage or a network transfer.

* **Stock** uses `fits.getheader(path)` or `fits.getheader(path, ext=1)`
  separately for every requested header.
* **Once** uses `with fits.open(path) as hdus` once per file and accesses
  the required `hdus[index].header` objects. For the catalog schemas it
  needs only the first extension, so both Astropy approaches open each
  file once.
* **Prior** runs the same calls as Stock inside `rt.accelerate_fits()`.
  Rust scans card images while Astropy opens each file, builds HDUs and
  closes the file.
* **Current** keeps Stock's code inside `rt.accelerate_fits_getheader()`.
  Rust reads the required header blocks directly. Python builds a new
  Astropy `Header` and `Card` objects. There is no retained header cache.

The [COS notebook](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/AsnFile/AsnFile.ipynb)
displays association diagnostics. We run the diagnostics over both
associations in order. Each call begins with their paths, uses `Table.read`,
selects `EXP-FP` members in association order and constructs local paths to
the segment-A exposures. It reads `ASN_ID`, `EXPTIME`, `CENWAVE` and
`FPPOS`. Even the zero-second exposure must appear in the returned rows.
We omit recursive filename searches, segment-B path discovery, formatting,
printing, edits to the tables and subsequent calibration. The
[schema task](https://docs.astropy.org/en/stable/io/fits/usage/table.html)
reads `NAXIS2`, `NAXIS1`, `TFIELDS` and each ordered `TTYPEi` and `TFORMi`.
It exercises lazy value parsing as well as file access.

## Inputs and credit

The [manifest](inputs.json) pins names, lengths, groups and full SHA-256
digests. Files are processed in filename order within each group. Catalog
schemas use Legacy Survey before SDSS. [Acquisition](inputs.py) verifies
initial and final bytes. Reprocessing at an archive can change a product.
Stop on a mismatch.

* NASA and ESA's Hubble Space Telescope observed PDS 456 in
  [program 15309](https://www.stsci.edu/hst-program-info/program/?program=15309),
  PI Fred Hamann. The associations `ldif01010_asn.fits` and
  `ldif02010_asn.fits` each identify four exposures and a product.
  The Mikulski Archive for Space Telescopes (MAST) supplies these files.
  AURA operates STScI for NASA under contract NAS5-26555.
* NASA, ESA and CSA's James Webb Space Telescope observed TYC 4433-1800-1
  during program 1128, observation 006. We use the [same 15 NRS2 files](../development369/METHOD.md#observation-and-attribution)
  from MAST as the keyword comparison. AURA operates STScI for NASA under
  contract NAS5-03127. See the [MAST acknowledgements](https://archive.stsci.edu/publishing/mission-acknowledgements).
* The [DESI Legacy Imaging Surveys DR9](https://www.legacysurvey.org/dr9/files/)
  north sweep `sweep-180p045-190p050` and its photo-z companion each
  have 2,014,996 rows, with 115 and 14 fields respectively. See the
  [Legacy Surveys acknowledgments](https://www.legacysurvey.org/acknowledgment/).
* The [SDSS DR16 quasar](https://www.sdss4.org/dr16/algorithms/qso_catalog/)
  superset has 1,440,615 rows with 97 columns. The main catalog has
  750,414 rows with 183 columns. See the [SDSS credit instructions](https://www.sdss4.org/collaboration/citing-sdss/).

## Decisions fixed before the hosted run

Local trials check that the [schedule](study.py), [workers](run.py) and
[GitHub workflow](../../../.github/workflows/fits-headers.yml) agree on
the contract. Only complete measurements from the hosted run qualify.
A small [independent reader](inputs.py) uses Python's standard library
to derive the [answers](reference.json) from these specific files. It
handles their limited syntax. It cannot parse arbitrary FITS files.

The [preflight](field_check.py) checks all 58 headers, lazy state, edits,
serialization, output types, absence of warnings and independent rereads.
[Every invocation](outcome.py) checks the output against the frozen
answers after stopping the timer. For headers that includes order, card
images, keyword indices and the initially materialized values. The two
workflows check all returned values and their types. For evidence on
files outside this sample and the limits of these checks see the
[parity obligations](PROOF.md).

Time the operation including scope entry and exit, local file access,
closing the files, and the returned lists. Exclude startup, imports, the
initial list of paths, worker communication, explicit collection before
each visit, output verification and destruction of the returned lists.

The [driver](measure.sh) uses uv, CPython 3.12.16, Astropy 7.2.4, NumPy
2.5.5, one release wheel and one logical CPU. Original workers never
import Rastropy. Each task gets eight separate persistent workers, two
for each arm. Only one runs a request at a time. Each worker first makes
one warm-up visit including a dispatch audit for both accelerated methods.
Every invocation must return the canonical result, emit no warnings and
restore the original bindings. Recheck input, build and source identities.
Abort on error. Preserve partial results separately if a task fails.

Six independently shuffled eight-round blocks use all cyclic shifts of
`0 1 7 2 6 3 5 4` with randomized arm labels and row order. Each worker
appears in each position once per block. Each directed pair occurs once
in adjacent positions within a row over the block. Schedule seeds are
3,702,026 plus the zero-based task number. The 48 rounds per task give
2,304 recorded visits and 3,840 timed whole invocations across all six
tasks, plus 48 warm-up visits (80 whole invocations). Keep every round. No outcome-based retry.

### Reading the charts

Use elapsed nanoseconds summed within each visit divided by its invocation
count. Display medians for each first worker. Divide the paired first-worker
times **within each round** before taking the median ratio. The central
comparison is Stock divided by Current. Also report Stock divided by Prior
and by Once, Once divided by Current and by Prior, and Prior divided by
Current. A ratio above one favors the second arm.

Use the 2.5th and 97.5th percentiles of 10,000 paired round bootstrap
medians. Generate the index matrix with `np.random.default_rng(3702026)`
for each task and share it across ratios. For each arm, divide its first
worker by its independent repeat. Withhold a comparison unless **both**
corresponding repeat intervals lie within 0.95–1.05 inclusive. Publish
the actual times and the repeat checks even then. Label a gain only for
a median above 1.05 and lower endpoint above 1. Label a slowdown only
for a median below 0.95 and upper endpoint below 1. Other qualified
comparisons are inconclusive. Count a 100× win only when the lower
endpoint is at least 100. The intervals describe within-run variation
without a multiple-comparison correction. They cannot predict another
machine, filesystem, observation or selection algorithm. Peak RSS is a
worker high-water mark, including imports and checks.

## Reproduce

On Linux with uv, Rust, curl, taskset and unzip, from a clean checkout
of the measured commit, specify a new output path under an existing
directory. Set `FITS_METADATA` to a directory containing the pinned files
to skip the download.

```bash
bash docs/benchmarks/development370/measure.sh "$PWD/benchmark-results-fits-headers"
```
