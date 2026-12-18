# Reading and writing FITS tables in an SDSS catalog job

[Measurement driver](measure.py) · [Four single-CPU jobs](../../../.github/workflows/sdss-table-io.yml) · [Reference study](../development348/README.md)

## Inputs and timing boundaries

Use the hash-checked SDSS DR7 quasar catalog and the original
[photometry preparation](../development335/measure.py). For each
catalog, retrieve every quasar by name in order of redshift. Keep
band order within each quasar. Both the input and output are FITS
tables with 75-byte records. The primary endpoint is elapsed time
from the start of Table.read through the return from Table.write,
including building the name index, selecting the rows and entering
and leaving each applicable scope. Retain those four stage clocks
and process CPU time as secondary measures.

| Rows | Input | Operation |
|---:|---|---|
| 10,000 | First 10,000 quasars, g band | Read, index, select, write |
| 105,783 | All quasars, g band | Read, index, select, write |
| 528,915 | All quasars, five bands | Read, index, select, write |
| 4,231,320 | Eight copies of the ordered five-band records | Read and rewrite only |

The final case tests the cost of a 317,355,840-byte file. It skips
indexing and lookup. All sizes overlap. Repetition adds no objects,
independent observations or votes to the ten-project comparison.

Use one logical CPU and the locked uv environment. Use a fresh process
per case. Rotate case order across the four hosts. Keep every timed
round and record the process high-water RSS including checks. Files
are local and the OS may cache them. No fsync. Exclude startup, data
preparation, garbage collection before each visit, validation and file
removal from the clocks.

## Four arms

* Stock and Repeat run unmodified Astropy on the same prepared source.
* Prior uses Astropy for input and the previous Rust packer for output,
  retaining the temporary view's column copies. The driver selects
  this behavior with a private switch in the same build.
* Current enables accelerate_fits_tables() separately around the read
  and the write. Its Rust check can omit empty masks. Only the parent
  record handles retained columns during cleanup.
* Prior and Current use the same direct Rust lookup and indexed slicing
  during selection. Astropy builds the index in all four arms.

Use one warm-up round per host and size to check actual dispatch. Do
not collect dispatch counts during timed rounds. Require exact agreement
on recorded input and output index state, column digests, selected
positions, query bytes and output file hash. Check for warnings, restored
bindings, source changes and input aliasing. Compare the catalog results
with the previous reference study. The [independent byte calculation](../development346/oracle.py)
also supplies the expected output for each catalog and the full input,
output and column hashes for the larger I/O case.

## Analysis

Use eight scored rounds in two randomized Williams blocks per host and
case. Each arm occurs in each position and immediately precedes every
other arm once per block. Seed Python random.Random with 349202612 plus
ten times the host slot plus the zero-based case number. Report median
milliseconds and the median of 32 within-round ratios. Resample whole
rounds within each fixed host using NumPy default_rng(349202612) and
shape (10000, 4, 8). Use central 95% percentile intervals. Withhold
speedups if the Stock / Repeat interval extends outside 0.95–1.05.
A gain needs a median above 1.05 and a lower bound above 1. A regression
needs a median below 0.95 and an upper bound below 1. Require a lower
bound above 100 to clear 100×.
