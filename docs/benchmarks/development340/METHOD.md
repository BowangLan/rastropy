# Copying metadata during CCD export

[Palomar LFC archive](https://zenodo.org/records/3254683) ·
[Input digests](../development236/inputs.json) ·
[Frame lists and FITS operations](../../../benchmarks/lfc_fits.py)

Run on the 4,128 × 2,080 unsigned 16-bit frames from the
published reduction examples. Medium uses one exposure of VV124.
Large uses six frames and Super uses fourteen. This gives 8,586,240,
51,517,440 and 120,207,360 pixels. Use the original files in order.
Verify the archive and all selected inputs before use. Each size runs
on a separate Linux host pinned to one logical CPU with one numerical
thread. CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5 are locked.

## Three separate measurements

1. Call `ccd.header.copy()` for every frame. Source CCDData objects
   are already in memory. Repeat the list floor(192 / frame count)
   times per visit.
2. Call `ccd.to_hdu()` on each prepared CCDData, including construction
   of the HDU list and the two header copies. Repeat floor(24 / frame
   count) times. Pixels stay in memory.
3. Read each original file with CCDData, record the filename, write
   FITS with checksums to a fresh byte stream, reopen with checksum
   validation, access the pixels and check them against the input.
   Verify the data sum and checksum. Use the same fixed checksum
   timestamp for all arms. Run this list once.

Each measurement includes scope entry and restoration once per batch.
Record wall and process CPU nanoseconds and batch counts. Report median
time per list. Source preparation, garbage collection, data hashing and
dispatch inspection are outside the measured regions. A worker's
peak RSS includes the prepared frames and validation. All workers
remain resident and take turns. These operations overlap in purpose
and their durations cannot be added.

## Comparison

Use four fresh interpreters, one per arm. Stock and Control use
unmodified Astropy. Previous and Current share one Rust wheel. For the
file operation both enable `accelerate_fits()`. Only Current enables
`accelerate_fits_header_copies()`, for all three measurements.
Previous thus provides another original run for the first two tasks.
No arm modifies the science source files.

Start with a validation round in the order listed above. Then use
three blocks of the [four-arm schedule](../development275/schedule.py)
for 12 measured rounds. Each arm occupies every position once per
block and precedes every other arm once. No timing-based exclusions
or retries. Report the median within-round ratio and a percentile
95% interval from 10,000 bootstrap replicates of whole rounds using
NumPy default_rng(3402026). Require the full stock repeat interval
inside [0.95, 1.05]. With stable controls, a gain requires a median
above 1.05 and lower bound above 1. A loss requires a median below
0.95 and upper bound below 1. Other differences are inconclusive.
These measurements do not count as additional project votes.

Require equal observations per task across every visit. For the last
result in each batch check ordered card state, keyword positions,
serialized headers, independent cards and the identity of the pixel
array for HDU export. For the file operation check the entire output
byte digest, pixels, checksum results, header and lazy loading state.
Check the input state, method restoration and warnings for each visit.
Keep the ordinary WCS date corrections. Audit native calls on warmup.

## Replay

At the measured commit run the following commands with Rust, uv, curl
and unzip. Set LFC_ARCHIVE to the verified archive to reuse it.

```sh
bash docs/benchmarks/development340/measure.sh medium "$(mktemp -d)"
bash docs/benchmarks/development340/measure.sh large "$(mktemp -d)"
bash docs/benchmarks/development340/measure.sh super "$(mktemp -d)"
```
