# Finding targets in a photometry catalog

The [Astropy indexing guide](https://docs.astropy.org/en/latest/table/indexing.html)
describes list and array requests on an existing index. We use those
operations to put a photometry catalog in target-list order. We derive
the list from the redshifts in the [SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php).
This is a constructed workload on survey data. There is no claim about
the prevalence of this recipe among astronomers.

Use the [archive and column mapping](../development334/METHOD.md) with
the pinned SHA-256 in [sky_search.py](../../../benchmarks/sky_search.py).
Prefix the first 18 characters of each data line with J. Require all
105,783 names to be unique before expanding into bands. Keep the original
photometry, errors and sentinels. Prepare one local FITS file per size
and one Unicode array of names in stable ascending redshift order.

| Size | Target list | Bands per quasar | Output rows |
|---|---|---|---:|
| Medium | First 10,000 quasars | g | 10,000 |
| Large | All 105,783 | g | 105,783 |
| Super | All 105,783 | u, g, r, i, z | 528,915 |

## Timing boundaries

All three measurements in one visit share the same call. The times
overlap and must never be summed.

1. **Find positions** times `positions = table.loc_indices[names]`
   with a prepared name index. Include entry into and exit from
   `accelerate_index_lookup()` in the candidate. Both original arms
   enter and exit a null context.
2. **Select rows** includes finding positions, then `table[positions]`
   with Astropy's default index propagation.
3. **FITS to FITS** starts at `Table.read` with default byte columns,
   builds the name index, selects the rows and writes the new FITS file.

Use one pinned CPU and single-threaded numerical libraries. Record
elapsed and process CPU nanoseconds, and cumulative process peak RSS
including checks and setup. Exclude download, target generation, initial
file preparation, imports before the benchmark, garbage collection
before each visit and output checks. Use warm local storage without fsync.

## Correctness and controls

In every visit, independently derive the exact row positions from the
original row number and band count. Check list and scalar classes, order,
multiplicity, output storage independence, table class, column metadata,
dtype, strides, flags, complete column bytes, index values and row labels,
primary key, warnings, method restoration and FITS bytes. Compare file and
array digests across arms and jobs. Check the input file before and after.
Require a single native ASCII dispatch in each traced candidate warmup and
none in either stock warmup. Turn off tracing for all timed visits.

Run [four jobs](../../../.github/workflows/sdss-name-lookup.yml), each with a
fresh interpreter per size, rotating size order by job number. Within a size
run one unscored stock, repeat and candidate triplet, then two shuffled
blocks of all six permutations. Use Python Random seeded by 335202612
plus ten times the job number plus the zero-based size number. Use every
round from all four jobs. Reject incomplete records. No timing-based retries.

Report medians per arm and medians of 48 paired ratios. Resample 12 complete
rounds with replacement within each job, using NumPy default_rng(335202612)
and a (10000, 4, 12) array of indices for both comparisons. Report the
2.5th and 97.5th percentiles of resampled medians, conditional on these
hosts. Suppress speedups whose stock versus stock repeat interval falls
outside [0.95, 1.05]. Mark faster if the ratio exceeds 1.05 and the lower
bound exceeds 1. Mark slower below 0.95 with upper bound below 1.
Other results are inconclusive. Report all sizes for both clocks.
These comparisons carry no additional weight in the ten-project study.

## Reproduction

Use the [workflow](../../../.github/workflows/sdss-name-lookup.yml) or
run locally on Linux x86-64 with Rust, uv and curl. Set slot to 0 through 3
on four machines and keep their outputs separate.

```sh
slot=0
out=$(mktemp -d)
curl -fsSL https://das.sdss.org/va/qsocat/dr7qso.dat.gz -o "$out/dr7.gz"
uv sync --locked --extra benchmark-data --python 3.12.16 --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(.venv/bin/python -c 'import os; print(min(os.sched_getaffinity(0)))')
for index in 0 1 2; do
    taskset -c "$cpu" .venv/bin/python -sB docs/benchmarks/development335/measure.py \
        "$slot" "$index" "$out/dr7.gz" "$out"
done
```
