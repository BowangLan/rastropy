# Fermi LAT event flags

[FITS tables](https://docs.astropy.org/en/stable/io/fits/usage/table.html)
store logical fields as L and packed bit fields as X. The [Pass 8 event
columns](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
include two 32X fields. The [mission guide](https://fermi.gsfc.nasa.gov/ssc/data/analysis/documentation/Pass8_usage.html)
documents the SOURCE class and FRONT conversion type. This study covers
Astropy FITS conversion, filtering and export. A diagnostic table omits
GTIs, response metadata, quality cuts and exposure corrections. Use NASA
tools with the full mission product for scientific inference.

## Fixed inputs

Use the [public week 448 photon file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
authenticated by [this downloader](../development276/fetch.py). Confirm
the source SHA-256 before and after. The largest size reads the entire
unchanged file, including its original metadata. For the two smaller
sizes, [prepare](../../../benchmarks/fermi_flags.py) physically shorter
copies of the original EVENTS table. Patch NAXIS2, blank the two stale
extension checksum cards, preserve the first 20,160 bytes otherwise,
copy whole 98-byte rows and zero-pad the new final block. Omit later
extensions on these copies. Observation times in the header still
describe the whole week.

| Size | Input rows | SOURCE and FRONT | Rounds |
|---|---:|---:|---:|
| Medium | 100,000 | 43,950 | 16 |
| Large | 1,000,000 | 518,747 | 12 |
| Super | 3,776,789 | 1,902,893 | 8 |

The overlapping event lists have no extra weight in the
[project panel](../../workflow-mix.md). This is a supplementary
high-energy workflow distinct from the selected H.E.S.S. spectral fit.

## Two complete measurements

1. Read all 23 columns with `Table.read(path, format="fits", hdu="EVENTS", memmap=True)`.
   The reader materializes the two flag columns. It may leave other
   columns mapped. Do not count the subsequent digest scans as read time.
2. Run the [example](../../../examples/fermi_flags.py) from a fresh FITS
   open through writing a new six-column file. Select the two flags,
   gather run and event IDs, times, energies and the two original bit
   arrays, build columns and serialize the binary table. Record the
   split between selection and writing. These nested phases are
   diagnostics and are paired within each execution. Neither is an
   independent additional workflow.

Include scope entry and exit, library allocations, FITS operations and
local buffered file I/O. The selection split includes scope entry.
The write split includes scope restoration. Exclude downloads, setup,
imports, compilation, audit context setup, validation, explicit GC,
heap trimming and output removal. The input is warm in the page cache.
No fsync. Report cumulative peak RSS including setup and checks. Later
cases can inherit earlier peaks. The parent holds the input reference
only as digests during measurement.

## Comparisons

Use a single logical CPU per job with one numerical thread. Four
persistent interpreters take turns. Stock and control use Astropy
alone. Previous and current install `accelerate_fits()` around each
call with dispatch recording. Build both release wheels with the
same toolchain. Previous is `0285519b5946b81b3dd98f902dba5591952b77d8`.
The previous scope already accelerates FITS headers. Keep both cases
in the same fixed order for all arms. Warm up each worker once.
Use the [balanced schedule](../development275/schedule.py) with four
rounds per block. Use the [paired ratio analysis](../development284/analysis.py)
with seed 2842026, 10,000 whole-round resamples, median wall-time
ratios and percentile 95% intervals. Include every measured round.

Require the entire stock/control interval in [0.95, 1.05] before
declaring a gain or regression. A gain requires a median above 1.05
and lower limit above 1. A regression needs a median below 0.95 and
upper limit below 1. Other differences are inconclusive. A 100× case
requires a stable control and a lower limit of at least 100. Intervals
assume exchangeable rounds within the job. They do not cover selection,
host differences or population uncertainty.

Require every call including warmup to agree with the first stock
observation for all recorded fields, array bytes and warnings and
require the expected dispatch. Compare six columns to an independent
decoder at fixed file offsets. For output, check both complete file
digest agreement and the independent 28-byte rows, padding and schema.
A failed check stops the job. Do not drop a failed case.

## Run

Use Linux x86-64, uv, Rust, a C compiler, Git history, curl and unzip.
Choose an empty folder outside the checkout. Set `FERMI_FILE` to an
absolute path to reuse a local copy. To measure a subset, pass the tier
names after the output directory.

```sh
out=$(mktemp -d)
bash docs/benchmarks/development288/measure.sh "$out" medium large super
```
