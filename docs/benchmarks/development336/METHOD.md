# SDSS row selection after a name search

Use the exact [inputs, target order and nested timing boundaries](../development335/METHOD.md)
from the name-lookup study. Keep the entire [SDSS DR7](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
workflow, including the default copy of the index and the same file writer.
Retain all 10,000 g-band rows, all 105,783 g-band rows or all 528,915
measurements in five bands. The latter two runs use the same target list.
This controlled comparison adds no votes to the ten-project study.

## Five configurations

Every arm calls the original Astropy `Table.read`, `add_index`,
`table.loc_indices[names]`, `table[key]` and `write`. Scope entry and exit
are timed. Inactive scopes use null contexts.

| Label | Name lookup | Key passed to Table | Slicing |
|---|---|---|---|
| Stock | Astropy | Original list | Astropy |
| Repeat | Astropy | Original list | Astropy |
| Lookup | Rastropy | Original list | Astropy |
| Manual | Rastropy | Explicit `np.asarray(positions, dtype=np.intp)` | Array relabeler |
| Rastropy | Rastropy | Original list | List conversion and array relabeler |

Lookup reproduces the previous configuration on this build. Verify
identical lookup source digests against the [first study](../development335/REPORT.md).
All arms run with the same release extension. Manual conversion is a
separate, caller-edited comparison and includes its conversion time.

## Timing and checks

Measure elapsed and process CPU nanoseconds from the start of the
lookup through scope exit, through the end of row selection and over
the full file job. Define **gather** by subtracting the first clock
from the second within the same visit, including slicing context entry
and exit. **Selection** includes lookup and gather. **FITS job** also
includes reading, building the index and writing. These times overlap.
Exclude download, initial data generation, validation and explicit garbage
collection. Files can be in the page cache. No fsync is requested.

Use four hosted jobs. Pin each to one CPU, cap numerical threads at
one, rotate size order and use a fresh interpreter per size. In the
[driver](measure.py), run one unscored cycle with dispatch tracing,
then ten rounds of a five-treatment Williams design including reversals.
Within a job and size each treatment occupies each position twice and
precedes each other treatment twice. Shuffle treatment labels and rounds
with Python Random using 336202612 plus ten times the job number plus
the zero-based size number. Retain all four jobs and all rounds. No
timing-based exclusions or retries.

Check every position against the independent source-layout oracle
and verify every column, index and FITS digest against the first study.
Require the original list of NumPy int64 labels, independent storage,
no warnings, and restoration of all three class bindings. Trace lookup
and list conversion in the unscored round. Check the slicing scope's
own counters for one accepted dense relabel on every Manual and
Rastropy visit. Report cumulative process peak RSS including setup
and validation. It is shared by all five arms.

## Analysis

Use medians over 40 visits per arm and size. Use the median of paired
ratios for comparisons. Resample whole rounds with replacement within
each fixed job using NumPy default_rng(336202612), shape (10000, 4, 10).
Use the 2.5 and 97.5 percentiles of medians for conditional intervals.
Report Stock / Repeat, Stock / Rastropy, Lookup / Rastropy and
Manual / Rastropy. If the stock repeat interval extends outside
[0.95, 1.05], show times and withhold speedups. Mark a comparison faster
if its median exceeds 1.05 and lower bound exceeds 1, slower below 0.95
with upper bound below 1. Other comparisons are inconclusive. No
population or familywise confidence claim follows.

## Replay

Follow the [GitHub workflow](../../../.github/workflows/sdss-indexed-selection.yml).
For local measurement use the [previous setup](../development335/METHOD.md#reproduction)
and replace the interpreter command in the loop with this one.

```sh
taskset -c "$cpu" .venv/bin/python -sB docs/benchmarks/development336/measure.py \
    "$slot" "$index" "$out/dr7.gz" "$out"
```
