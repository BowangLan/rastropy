# How long does it take to inspect FITS files?

The [Astropy function](https://docs.astropy.org/en/stable/io/fits/api/files.html#astropy.io.fits.info)
answers a practical question. Which headers, tables and images are in
this file? Calling `fits.info(path)` prints one line per header/data
unit (HDU). Calling `fits.info(path, output=False)` returns rows that
can be used to select an extension.

We found 33 calls in 25 notebooks in the [public notebook sample](../development368/README.md),
seven HST notebooks and 18 MAST notebooks. Examples include
[viewing COS data](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/ViewData/ViewData.ipynb)
and [opening TESS full-frame images](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/TESS/beginner_how_to_use_ffi/beginner_how_to_use_ffi.ipynb).
These examples motivate the default printed call. Returned rows and
the saved report are additional control tasks. We do not time entire
notebooks, estimate user frequency or add votes to the [ten-project
comparison](../../workflow-timings.md).

## Tasks and baselines

Use the unchanged [Python script](../../../examples/fits_file_inventory.py).
Each of the first six tasks prints the summaries for one group to
standard output redirected to a fresh `StringIO`, as a proxy for
captured output. This includes Astropy formatting and its writes,
excluding rendering by a notebook or terminal. Repeat those six tasks
returning all rows with `output=False`. The final task (`save`) opens
one new UTF-8 file, writes all 56 summaries in filename order, flushes
and closes it. It does not call `fsync`. Do not retain open inputs or
parsed headers between calls.

| Data | Files | HDUs | File bytes | Logical cards | Bytes printed |
|---|---:|---:|---:|---:|---:|
| Hubble COS | 10 | 28 | 11,759,040 | 4,178 | 2,719 |
| JWST NIRSpec | 15 | 105 | 40,651,200 | 5,025 | 8,670 |
| Kepler-69 | 17 | 51 | 7,439,040 | 4,527 | 5,780 |
| TESS sector 1 | 10 | 30 | 355,478,400 | 3,960 | 3,230 |
| DESI Legacy Surveys DR9 | 2 | 4 | 1,015,608,960 | 512 | 824 |
| SDSS DR16Q | 2 | 4 | 4,200,684,480 | 589 | 1,307 |
| Saved report | 56 | 222 | 5,631,621,120 | 18,791 | 22,530 |

File sizes describe the archive. The 222 padded headers occupy
1,909,440 bytes. The task reads metadata and can skip most payload
bytes. These are warm local file timings. They do not measure sustained
disk throughput or loading a 5.63 GB array.

* **Stock** uses the original Astropy function and does not import Rastropy.
* **Prior** enters `rt.accelerate_fits()` for each whole task. Rust
  splits cards while Astropy still builds HDUs and generates summaries.
* **Current** enters `rt.accelerate_fits_info()` for each whole task.
  Rust reads the fields needed for each summary. Astropy still formats
  and writes the text or returns ordinary tuples. See the [supported
  input domain and proof limits](PROOF.md).

## Inputs and credit

The [original manifest](../development370/inputs.json) and [extra file
list](extra.json) pin all names, lengths and full SHA-256 digests.
[Acquisition](inputs.py) verifies the entire files before and after
measurement. Stop on any mismatch. The data are not included in Git.

* See [observation details and credits](../development370/METHOD.md#inputs-and-credit)
  for Hubble PDS 456, program 15309 (PI Fred Hamann), JWST program 1128
  observation 006, the two DESI Legacy Surveys DR9 north sweep products
  and the SDSS DR16Q main and superset catalogs. Here the Hubble group
  includes the two associations and eight member exposures.
* NASA's Kepler and TESS missions supply the [17 Kepler-69 light curves](../development303/METHOD.md#data-and-timed-work)
  and [10 consecutive calibrated full-frame images](../development302/METHOD.md#inputs-and-scientific-scope)
  from TESS sector 1, camera 4, CCD 3 on day 206 of 2018. The Mikulski
  Archive for Space Telescopes provides the telescope files. See the
  [MAST acknowledgements](https://archive.stsci.edu/publishing/mission-acknowledgements).

## Fixed before hosted timing

Local checks exercise the protocol. Use the complete [hosted job](../../../.github/workflows/fits-info.yml)
for timings. Before measurement, [check](field_check.py) the script
in all three modes against the [frozen answers](reference.json)
derived directly from bytes by a limited reader independent of both
Astropy and Rust. Verify complete typed output, stdout, stream position,
report bytes, side effects, warning absence and binding restoration
[for every invocation](outcome.py). Before each task also verify module,
wheel, native library and host identities. Check file lengths and header
bytes at worker startup and after each task. Stop on error. Preserve any
partial results separately. No outcome-based retries.

The [driver](measure.sh) uses uv, one release wheel, CPython 3.12.16,
NumPy 2.5.5, Astropy 7.2.4 and one logical CPU. [Each task](run.py) gets six
separate persistent processes, two per mode. One acts at a time.
Each worker first runs one warm-up visit with dispatch auditing.
Require a Rust card split per HDU for Prior and one Rust summary call
per file for Current. Timed visits run without the audit. Batch three
complete invocations per visit for the two-file groups and one otherwise.
Sum the elapsed nanoseconds within each visit. Include scope entry and
exit, all file access and the returned results. Exclude startup and
imports, path selection, stream redirection, explicit collection before
each visit, worker communication, result verification, deallocation
after return, readback and removal of the output file.

The [schedule](study.py) uses eight shuffled blocks of six rounds.
Use all cyclic shifts of `0 1 5 2 4 3` with randomized labels and round
order. Each worker occupies every position once in a block. Each ordered
pair of distinct workers appears once in adjacent positions within rows
of the block. Use seed 3,722,026 plus the zero-based task index. Keep
all 48 rounds per task. Across 13 tasks this gives 3,744 timed visits
(6,048 complete invocations) plus 78 warm-up visits (126 invocations).

## Reading the comparisons

Display each first worker's median elapsed time per complete invocation.
Divide the two first-worker times **within each round**, then take the
median ratio. Compare Stock to Current, Stock to Prior and Prior to
Current. Higher than one favors the second implementation.

Use the 2.5th and 97.5th percentiles of 10,000 paired round bootstrap
medians. Generate indices with `np.random.default_rng(3722026)` separately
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
checkout of the measured revision. To reuse all 56 pinned files, set
`FITS_SUMMARIES` to their directory. Otherwise allow space for the
5.63 GB download plus build and environment files.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development372/measure.sh "$out/measurement"
ls "$out/measurement/records"
```
