# Reading the DR12Q superset and ZTF visits

Time the public Table.read call on the three binary
[study 232 inputs](../development232/inputs.jsonl). Use the
[preparation instructions](../development232/REPRODUCE.md) to regenerate them.
The first has six columns from the first 131,072 SDSS rows. The second
is the original DR12Q superset (546,856 rows, 23 columns, with vectors
of five floats). The final file contains five fields from 2,475,295 ZTF
DR24 visits. The two SDSS cases overlap.

Run [survey.py](survey.py) once on one logical CPU, using the locked
release extension. Use local files in one process, with the OS free
to cache file contents. Time scope entry and exit and preserve all
warnings with an always filter. Outside each clock, compare every
field digest to the corresponding raw binary record offsets and
widths, check column types, units, flags, strides, table metadata,
warning messages and origins, and require scope restoration. No
input may change. Archive observations, dispatch on the warm-up,
both clocks and the cumulative process memory high-water mark.

Compare stock, a second stock run and the public FITS tables scope.
For each size discard only the declared audit round and retain
18 measured rounds in three independently shuffled blocks of all
six permutations. Use Python random.Random with seed 34912024
plus the zero-based size number. Report median elapsed and CPU times,
median within-round ratios and 95% percentile intervals for 10,000
bootstrap draws of 18 rounds with replacement using NumPy default_rng
with the same seed. Withhold each ratio unless the corresponding
stock repeat interval fits inside 0.95–1.05. Use the same thresholds
as the [four-host study](METHOD.md). Keep these timings separate
from the full selection and export jobs.

From the repository root with a prepared uv environment, set
`inputs` to the directory holding medium.fits, large.fits and super.fits.

```bash
export PYTHONPATH="$PWD/src:$PWD" SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
study=docs/benchmarks/development349
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
out=$(mktemp -d)
taskset -c "$cpu" uv run --locked --no-sync python -B "$study/survey.py" "$inputs" "$out/survey.json"
```
