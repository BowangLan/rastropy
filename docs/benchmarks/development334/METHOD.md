# SDSS catalog construction from row records

## Inputs and work

Use the [SDSS DR7 quasar catalog](https://das.sdss.org/va/qsocat/dr7qso.dat.gz).
Check the [pinned digest and row count](../../../benchmarks/sky_search.py).
Skip the 80 header lines. Columns 2 to 4 give right ascension, declination
and redshift. Columns 5 to 14 give the five PSF magnitudes and their errors.
Preserve the published values, including sentinel values. Add the zero-based
catalog row number and the band number in ugriz order. This is a data
handling benchmark. There is no photometric validity cut.

| Size | Objects | Bands | Output rows |
|---|---:|---|---:|
| Medium | First 10,000 | g | 10,000 |
| Large | All 105,783 | g | 105,783 |
| Super | All 105,783 | ugriz | 528,915 |

Materialize a FITS table for each size before timing. Run the same Python
sorting recipe with original Astropy and with Rastropy. Measure four clocks.

* **FITS job** reads the table, calls Python `sorted` on its rows by
  increasing redshift, rebuilds a table and writes a new FITS file.
  Include row allocation, file access, scope entry and exit. This job uses
  a Python row stream. A column-oriented sort is a different program.
* **Indexed rows** times the nested `Table(rows=rows)` on the sorted
  Astropy Row list including scope setup and teardown.
* **Sequences** times `Table(rows=tuples, names=names)` on seven-field
  records prepared independently with a stable NumPy sort.
* **Dictionaries** times `Table(rows=records)` on the same scalar
  values packaged as ordinary dictionaries. Both separate constructor
  clocks include scope entry and exit and exclude producing the records.

All cases use the same Astropy classes and read the same values within
a size. Exclude survey download, decompression, initial FITS preparation,
first imports, garbage collection before each operation, and correctness
checks. Repeated file access benefits from the page cache. No fsync is
requested. Record process CPU and elapsed nanoseconds for each operation.
Peak resident memory is cumulative over the process, including preparation
and validation. These timings do not add projects to the workflow mix.

## Comparisons

Use one hosted job per size, a single CPU and one numerical thread.
Use the same process for all arms. Run one unscored stock, stock repeat
and accelerated triplet with dispatch tracing. Then execute all six
permutations of these arms once in the order in [measure.py](measure.py).
No timing-based retries or exclusions. Require the three Rust routes
on the traced accelerated visit only. Compare every output column's
name, class, shape, type, strides, flags, metadata and full value bytes.
Check table type, parent links, monotone redshifts, independent storage,
warnings, initializer restoration and complete FITS file digests.
Reject differences between representations and across arms. Hash the
input FITS file before and after all runs.

Report median elapsed time for each arm. Use the median of within-round
ratios for speed, with a paired percentile bootstrap over six complete
rounds, 10,000 resamples from NumPy default_rng seed 3342026 and the
2.5 and 97.5 percentiles. Withhold any speed claim for a clock unless
the entire stock/repeat interval lies in [0.95, 1.05]. Call a stable clock
faster if the median exceeds 1.05 and the lower limit exceeds 1. Call
it slower if the median is below 0.95 and the upper limit below 1.
Otherwise report inconclusive. Only individual measured operations
can be described by these ratios.

## Reproduction

The [workflow](../../../.github/workflows/sdss-rows.yml) downloads and
verifies the archive, builds the release extension with uv and maturin,
sets thread limits and runs each size. From a clean Linux x86-64 clone
with uv, Rust and curl, use the following for one local size.

```sh
out=$(mktemp -d)
curl -fsSL https://das.sdss.org/va/qsocat/dr7qso.dat.gz -o "$out/dr7.gz"
uv sync --locked --extra benchmark-data --python 3.12.16 --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" .venv/bin/python -sB docs/benchmarks/development334/measure.py medium "$out/dr7.gz" "$out/medium.json"
```
