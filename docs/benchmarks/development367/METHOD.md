# Loading independent catalog columns from FITS

## Why compare these calls?

The SDSS [BOSS pipeline](https://github.com/sdss/idlspec2d/blob/2062a6d26692db7d4bf518f34a616eba2106c53a/python/boss_drp/post/spSpec_reformat.py#L109-L140)
and [DESI survey tools](https://github.com/desihub/desitarget/blob/4bb0bc650348287fa9c5e40cdb7d0a4c447c8d4f/db/scripts/load_tractor_db#L343)
use `Table(fits.getdata(...))`. Astropy's
[structured-array constructor](https://docs.astropy.org/en/stable/table/construct_table.html)
normally makes an independent copy of every column. The separate
[FITS column interface](https://docs.astropy.org/en/stable/io/fits/usage/table.html)
allows scripts to keep low-level column definitions after the file closes.
These two imports have different output types, string representations and
metadata. Compare each with its own original Astropy call.

We use public survey files for these two operations. Neither the SDSS
pipeline nor the DESI loader is replayed end to end. No new votes enter
the [project comparison](../../workflow-timings.md). For a task needing
only a few fields, directly reading those fields may avoid substantial
work. For a table retaining FITS metadata, use `Table.read`.

## Inputs fixed in advance

| File | Rows | Fields | Row bytes | Text fields | Paired rounds |
|---|---:|---:|---:|---:|---:|
| DR12 prefix | 16,384 | 23 | 212 | 1 | 32 |
| DR12 superset | 546,856 | 23 | 212 | 1 | 20 |
| DR16 main | 750,414 | 183 | 2,290 | 9 | 16 |
| DR16 superset | 1,440,615 | 97 | 1,723 | 7 | 16 |

Use the [DR12Q](https://arxiv.org/abs/1608.06483) and
[DR16Q](https://arxiv.org/abs/2007.09001) releases. The
[three source files](../development366/METHOD.md#catalogs-and-inputs)
total 4,316,636,160 bytes. [Prefix construction](prefix.py) keeps the
first 16,384 complete records from DR12 and updates only the table row
count and block padding. There are no cuts, deduplication, reordering
or generated spectra. Both DR16 files have 74-element int32 arrays of
plate numbers and observation dates. The widest cells are 296 bytes.
See [SDSS credit](https://www.sdss4.org/collaboration/citing-sdss/).

## What is timed

Two calls run in sequence in each visit. The process delivers all columns
to a caller that may modify them. The file and method clocks are nested.
Do not add them. Garbage collection, checks and releasing the returned
objects happen outside the clocks.

1. **File to Table** starts before entering any scopes. Read the first
   extension with `fits.getdata(path, 1, memmap=True)`. Call `Table(rows)`
   with defaults, including decoding string fields and copying arrays.
   The inner **Table** clock covers this constructor alone. The outer
   clock ends when the function returns the result and a weak reference
   to the original record, including scope exit and input release.
2. **File to FITS columns** starts before scope entry. Open with
   `fits.open(path, memmap=True)`. Look up `hdu.data`, keep only a weak
   reference to that record, obtain `hdu.columns` and save its column
   identities. Call `hdus.close()`. The inner **close** clock measures
   that call alone. The outer clock includes scope exit and ends when
   the caller receives the closed list and independently usable columns.

Each import uses a fresh file object. The second import follows validation
and release of the first output. All input files are read for verification
before timing. Timings include actual page faults and mapping costs.
They do not represent cold storage, network downloads, interpreter startup
or a complete survey pipeline.

## Four isolated workers

[The runner](run.py) pins four persistent workers to the same single
logical CPU and uses a single thread per numerical library. Only one
worker processes a request at a time. All workers use the locked CPython
3.12.16 environment, Astropy 7.2.4 and NumPy 2.5.5. Original workers
have no Rastropy installation on their import path. Both accelerated
workers load the same separate release wheel.

| Worker | File to Table | File to FITS columns |
|---|---|---|
| Stock | Astropy | Astropy |
| Repeat | Astropy again | Astropy again |
| Copies | `accelerate_table_records()` | `accelerate_fits_close()` |
| Current | `accelerate_table_records()` plus `accelerate_fits_text()` | `accelerate_fits_close()` again |

The two accelerated close paths are identical and serve as a second
repeat check. Use Stock divided by Current as the primary comparison
for all four clocks. The Copies worker estimates the contribution of
copying alone for Table and tests the repeatability of accelerated close.
The deterministic [schedule](../development275/schedule.py) gives every
worker each position once in four rounds. Each ordered adjacent pair
occurs once per block. One separate audited warm-up precedes timing for
each worker and file. Record every scheduled round. No automatic retry,
outlier deletion or selection of the faster repeat.

## Validation outside the timers

[Byte-level reference](reference.py) reads the known FITS header region
without a FITS parser. It interprets each field format, verifies cumulative
widths, walks complete rows in blocks and hashes the raw bytes. For the
decoded table each ASCII byte independently becomes a little-endian
32-bit code point. The [frozen results](reference.jsonl) include offsets,
types, shapes and independent digests for every field.

[Every visit](outcomes.py) must match every field's name, type, shape,
storage and content digest. Also check table metadata, units, column
formats, independent writable owners, a scalar and a vector edit, weak
reference release, closed file and mapping state, retained column identities,
idempotence of a second close and absence of warnings. Check exact dispatch
counts on the warm-up, check restoration every time and repeat the source
file digests after all visits. Reject incomplete runs. See the
[assumptions, proof and unresolved cases](PROOF.md).

## Summary rule

Record wall and process CPU nanoseconds and cumulative peak process RSS
in KiB. Peak memory includes mapped pages, both imports and validation.
Report median elapsed time for each worker, median of the within-round
speed ratios and a 95% paired percentile interval. For each file use
10,000 resamples of complete rounds with replacement, NumPy's default
generator with seed 3672026 and linear interpolation. Reuse the same
draws for all clocks. Withhold a verdict when the Stock / Repeat interval
leaves [0.95, 1.05]. For the two low-level FITS clocks apply the same
check to Copies / Current. Show inconclusive and slower outcomes.

A gain needs a median above 1.05 and lower endpoint above 1. A slowdown
needs a median below 0.95 and upper endpoint below 1. A claim of at
least 100× requires a lower endpoint of at least 100. These intervals
describe within-run variation, without adjustment for multiple comparisons,
serial correlation, other hosts or different layouts.

## Reproduce

Use a clean Linux x86-64 checkout, Git, uv, a Rust toolchain, curl,
unzip and taskset. Allow room for the 4.32 GB of input, builds and
several concurrent memory mappings. A host with at least 12 GiB of RAM
helps keep the largest source file resident. Memory pressure can cause
repeated disk reads. Set `SDSS_CATALOGS` to an existing folder with
the three original files to reuse local data.

```bash
study=docs/benchmarks/development367
parent=$(mktemp -d)
bash "$study/measure.sh" "$parent/output"
ls "$parent/output/records"
```
