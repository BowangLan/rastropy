# Reading FITS tables and making sky maps

We compare the same [`Table.read` calls](../../../examples/catalog_counts.py)
and whole jobs in three settings. The library can change how it
checks for missing measurements. Other work includes reading bytes
from disk, constructing columns, binning positions and writing the
map. These costs can limit the benefit of a faster NaN check.

## Why these calls?

The [public notebook survey](../development368/README.md) found 162
`Table.read` sites in 62 notebooks. [Inspecting their arguments](forms.json)
found 71 with just one positional argument. Another 27 passed a path
or file and the `hdu` keyword. Of 28 keyword selections overall, 20
were integers and eight were names. Another 24 calls passed two
positional arguments. The [DESI introduction](https://github.com/desihub/tutorials/blob/3c97d1d31d0dd3eada3a6eab700ae0130243da51/01_getting_started/EDR/intro_to_DESI_EDR_files.ipynb)
illustrates named selectors and the [Redrock tutorial](https://github.com/desihub/tutorials/blob/3c97d1d31d0dd3eada3a6eab700ae0130243da51/02_digging_deeper/RedrockOutputs.ipynb)
also passes a table name positionally.

Only three sites set `format="fits"` explicitly. Among 122 calls
without a format, paths and selectors can still identify likely FITS
uses. In total **46 sites in 21 notebooks** have an explicit FITS
format, a literal FITS suffix or an `hdu` keyword. The count includes
each site once. A second positional argument alone gives no vote.
These are source indications. We do not know which files were read
in a session, how often a call ran or how many used a supported
layout. See [the scanner](forms.py) and the [pinned repositories](../development368/revisions.txt).
No notebook is executed.

## Inputs

The [manifest](tasks.py) specifies the exact files, hashes, offsets,
selector and position columns. One invocation reads one table and
produces one count image. Use the file’s default table unless a
selector appears here. Count masked columns from the raw input
including blank strings.

| Public observation | Selector | Rows | Fields | Missing fields | Rounds |
|---|---|---:|---:|---:|---:|
| DESI EDR | `"FIBERMAP"` | 3,466 | 70 | 5 | 48 |
| DESI EDR | `"EXP_FIBERMAP"` | 9,594 | 26 | 0 | 48 |
| SDSS DR12 sample | Default | 16,384 | 23 | 0 | 48 |
| SDSS DR12 superset | Default | 546,856 | 23 | 0 | 30 |
| Fermi LAT, week 448 | `1` | 3,776,789 | 23 | 0 | 24 |
| Legacy Surveys DR9 north | Default | 2,014,996 | 115 | 7 | 24 |
| SDSS DR16Q | Default | 750,414 | 183 | 19 | 18 |
| SDSS DR16 superset | Default | 1,440,615 | 97 | 2 | 18 |

The [DESI Redrock tables](https://data.desi.lbl.gov/public/edr/spectro/redux/fuji/healpix/sv3/dark/260/26065/redrock-sv3-dark-26065.fits)
share a file. The small fiber table is below the 4,096-row threshold.
Use `TARGET_RA` and `TARGET_DEC` for this table and `FIBER_RA` and
`FIBER_DEC` for the exposure table. The [DR12 prefix](../development367/prefix.py)
is a subset of the [full DR12 catalog](https://www.sdss4.org/dr12/algorithms/boss-dr12-quasar-catalog/).
The [DR16 main catalog and superset](https://www.sdss4.org/dr16/algorithms/qso_catalog/)
share objects. [Lyke et al.](https://arxiv.org/abs/2007.09001) describe
the quasar catalog. No independence across samples is assumed.

The [LAT events](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
include two 32-bit flag arrays. The [DR9 sweep](https://www.legacysurvey.org/dr9/catalogs/)
includes a logical field and Gaia measurements with missing values.
These four surveys all provide longitudes and latitudes in degrees.
Use `RA` and `DEC` outside DESI. This deliberately simple map counts
each row at most once. No quality cuts, calibration, deduplication,
completeness correction or exposure weighting.

## Methods

| Arm | Read scope | What runs |
|---|---|---|
| `stock` | No scope | Astropy 7.2.4 in a process that never imports Rastropy |
| `prior` | `rt.accelerate_fits_tables()` | Skip invalid-value checks only for qualified complete tables, here both DR12 cases |
| `current` | `rt.accelerate_fits_tables(masks=True)` | Supply numeric NaN masks on seven tables and delegate the small DESI table |

Keep `mask_invalid=True` and `memmap=False`. Specifying
[`memmap=True` in this version](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/connect.py#L239-L272)
turns off invalid-value masking, which can change the public result.
The [supported domain and proof limits](PROOF.md) apply. This
comparison does not time the [separate FITS record constructor](../development367/README.md).

Each invocation has two clocks. The **read** clock includes context
entry, `read_table` with format detection, all file and column work,
and context exit. The **map** clock starts at the same instant and
ends after `write_map` writes and closes a fresh FITS file. Both use
the same read result. No explicit storage flush. Count unmasked
positions with longitude in [0,360) and latitude in [−90,90] in
one-degree cells running westward. Include the north pole in the
last row. Each signed 64-bit FITS image, including header, occupies
521,280 bytes. The full job includes NumPy work and stock FITS writing
in all three arms.

## Checks outside the clocks

1. Check file sizes and SHA-256. The [reference](oracle.py) imports
   neither library. It parses the selected table’s fixed-width cards,
   walks the packed records in chunks, tests exponent and fraction
   bits, identifies blank text and expands logical and bit flags.
   It bins positions with `np.histogram2d`. Recompute and compare
   the [pinned values](reference.jsonl) before timing.
2. In another process use [only Astropy](observed.py) to record
   [the remaining state](observed.jsonl). Include column and mask
   storage hierarchies, table metadata, units, fill values, format,
   parent references, warning categories, messages and sites, plus
   the entire exported file. [Verify dispatch](field_check.py) on
   the exact input views before the clocked workers start.
   [Negative controls](negative.py) change 14 properties one at a time,
   including mask bits, fill values, row bytes, metadata, warnings and
   file contents. Require the unchanged result to pass and all damaged
   results to fail.
3. [Validate each visit](outcome.py) against both sources. Check
   returned type, column order, dtypes, shape, stride, offset, flags,
   masks, parent and owner relationships. For the ordinary fields
   a hash of the common packed buffer plus checked byte ranges covers
   every field, including bytes hidden by masks. Hash converted flags
   separately. Check all 64,800 map pixels and the complete FITS
   export. Reject unexpected stdout, binding changes, missing warnings
   or output differences. Stop on failure and retain completed tasks.

## Schedule and interpretation

Use uv, CPython 3.12.16, NumPy 2.5.5, a release wheel and one logical
CPU on Linux x86-64. Run two independent persistent processes per
method and per table. Warm each once with dispatch capture and then
disable capture. Serialize visits on warm local files. In each block
randomize worker labels and the order of the six cyclic shifts of
`0 1 5 2 4 3`. Use seed 3,772,026 plus the zero-based table index.
Every worker occupies each position once and immediately precedes
each other worker once within rows per block. Across eight tasks
there are 258 rounds and 1,548 timed invocations plus 48 warm-ups.
The nested read and map timings describe the same invocations.

Exclude process startup, imports, input downloads, communication,
explicit garbage collection, validation, removal of the output and
release of the returned table. Record wall time and process CPU
time. Peak worker RSS includes imports, preparation and checks.
Record all rounds. Elapsed medians use each method’s first worker.
For all three ordered comparisons use the median within-round
baseline-to-candidate elapsed ratio. The primary comparison is
stock divided by current. A ratio above one favors the candidate.

For each task use `np.random.default_rng(3772026)` for 10,000 paired
bootstrap resamples of whole rounds with replacement. Share indices
across contrasts, repeat checks and clocks. Report the 2.5th and
97.5th percentiles of medians. Check the first worker against its
repeat for each arm and clock. Withhold a comparison if either
repeat interval extends outside 0.95–1.05. A gain requires a median
above 1.05 and a lower endpoint above one. A slowdown requires a
median below 0.95 and an upper endpoint below one. Call the remaining
eligible results inconclusive. The 100× threshold requires a lower
endpoint of at least 100. These intervals address within-run noise
without a multiple-comparison adjustment. File caches, processors
and catalog layouts can alter results. No extra votes enter the
[project comparison](../../workflow-timings.md).

## Reproduce

Use a clean Linux x86-64 checkout with uv, Rust, curl, taskset and
unzip. Reserve space for about 5.6 GB of unique FITS inputs plus
builds and scratch files. Use a machine large enough to hold the
2.48 GB table, file cache and six resident workers. For local reuse,
set `SDSS_CATALOGS` to the directory with the three original SDSS
files. `DESI_CATALOG`, `FERMI_EVENTS` and `LEGACY_SWEEP` each take
a path to one original input. The script downloads missing inputs
when the corresponding variable is unset.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development377/measure.sh "$out/catalogs"
```

The [runner](run.py) saves JSON records in `$out/catalogs/records`.
Use the [survey checkout instructions](../development368/README.md)
to reproduce the optional argument count, with `repos` set to the
directory containing the bare repositories.

```bash
export PYTHONPATH="$PWD"
study=docs/benchmarks/development377
uv run --locked --no-sync python -B "$study/forms.py" "$repos" | cmp - "$study/forms.json"
```
