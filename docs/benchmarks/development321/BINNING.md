# Six-hour scatter on Kepler-69

Use the [pinned MAST inputs](../development215/notebook/data.json)
and [download helper](../development272/kepler_inputs.py). Read all
17 FITS light curves. The first case retains every finite time and
the second also requires zero SAP_QUALITY and finite PDCSAP_FLUX.
Use the stated TDB reference epoch, a float32 electron per second
column and `aggregate_downsample` with six-hour bins and `np.nanstd`.
Require the original warning sequence under the always filter and
one accepted callback. Source construction, data retrieval, explicit
garbage collection and output checks are outside the clock.

Time a fresh series each visit, in one local process on a single
logical CPU with all packages already imported. Include scope entry
and exit. Each case gets a warmup for each arm and twelve timed rounds
in two shuffled blocks of all six possible orders. Use two original
calls without a scope and one with `accelerate_downsampling()`.
Use the same [control thresholds and paired bootstrap](METHOD.md)
as for ZTF. Report separately. This measures a prepared Kepler series,
with no additional project votes. Keep the full records.

Run from a checkout with the release extension and locked environment.

```sh
python3 -IS docs/benchmarks/development272/kepler_inputs.py
export PYTHONPATH="$PWD/src:$PWD" TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" .venv/bin/python -B docs/benchmarks/development321/binning.py /tmp/time-bins.json
```

[The separate comparison](kepler.py) exercises both standard deviation
and variance for unit-bearing and unitless columns.
