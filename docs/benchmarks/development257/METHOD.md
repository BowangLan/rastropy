# Reproduce the clock conversion measurements

Use Linux x86-64, taskset, uv and a release build on the locked CPython
3.12 profile. The installed application must expose all four native clock
routes. If any are absent the gate fails. The worker imports Astropy's
original classes in every role. Neither stock role imports Rastropy.
Each worker validates the complete file hash, warming the page cache,
then warms its own path with 256 rows. Imports and warm-up are untimed.

```sh
uv sync --locked --python 3.12.16 --extra parquet
uv run --locked --no-sync python -m benchmarks.time_objects download
uv run --locked --no-sync python -m benchmarks.time_objects run --tiers medium large super
uv run --locked --no-sync python -m benchmarks.time_objects audit --tiers medium large super
```

The downloader checks about 534 MB of original survey data. Use `--data`
to select a different directory. Each run creates a new journal with
exclusive access. Use `--output` to select another journal. By default the
launcher pins the first available CPU. Override with `--cpu`. The default
smoke tier is 512 rows. A single case can be selected with `--cases utc`.
Use the same case and tier order during the audit. The audit requires
only the runner, journal, Python and NumPy.

| File and task | Medium | Large | Super |
|---|---:|---:|---:|
| NEOWISE UTC-aware calendar exports | 4,096 | 16,384 | 65,536 |
| NEOWISE naive calendar exports | 32,768 | 262,144 | 732,246 |
| Fermi interarrival durations | 32,768 | 131,072 | 1,048,576 |

Tiers are task-specific observation counts. The super naive case reads
the complete [NEOWISE file](https://nasa-irsa-wise.s3.us-west-2.amazonaws.com/wise/neowiser/catalogs/p1bs_psd/healpix_k5/year1/neowiser-healpix_k5-year1.parquet/healpix_k0=0/healpix_k5=0/part0.snappy.parquet).
Read the first n visits' MJD values with one Parquet reader thread,
construct UTC Time and export to Python datetime. The aware path requests
the standard UTC singleton. For the [Fermi LAT week 448 FITS file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits),
take n successive TIME differences from n + 1 events in file order in
seconds. Construct TT TimeDelta and export to Python timedelta.
Reconstruct the original Astropy class from Python objects in both tasks.
These are engineered workloads on observed timestamps. They do not run
an entire downstream package.

## What counts

The primary endpoint is elapsed time from entering the scope and opening
the file through returning the object vector and leaving the scope.
Export alone excludes the file, initial construction and scope overhead.
Import includes a new scope. The round trip charges both scopes, input
and both conversions. Returning to Astropy can lose precision at a
microsecond boundary. Compare the candidate's reconstructed Julian parts
with the same stock conversion, never with the pre-rounded input.

Each cell first runs untimed qualification in independent A and C
processes. C must dispatch the two expected native paths exactly once.
Then time six paired rounds with every permutation of A, B, C once.
A and B are both stock. C uses `accelerate_datetime()`. One worker runs
at a time. Each receives a fresh interpreter and five one-thread settings.
The timed calls have no dispatch capture. All workers compare full output
digests including signed days, integer fields, timezone identity checks,
fold, all four Julian arrays and layout. Unexpected warnings fail the
worker. The recorded Linux peak RSS includes validation, imports,
warm-up and file-backed pages. It is not incremental scratch allocation.

Use the ratio of medians for A/C and A/B. Take the 2.5th and 97.5th
percentiles over all 46,656 ordered paired six-round bootstrap samples.
Qualify a stage only when the A/B interval is inside [0.95, 1.05] and
the A/C lower bound reaches 100. Six rounds give limited statistical
precision. These endpoints are correlated, share data and have no
population weighting or multiplicity correction. No element count or
stage is a vote for the 90% workflow target.

The [runner](../../../benchmarks/time_objects.py) checks schedule, source
digest, file identity, stable runtime, native binary, dispatch evidence,
digest equality, sample sizes and time arithmetic. [Negative tests](../../../tests/test_time_objects_benchmark.py)
exercise altered and missing records. A digest comparison is empirical
validation. Replacing the code and the complete journal together would
defeat local integrity checks.
