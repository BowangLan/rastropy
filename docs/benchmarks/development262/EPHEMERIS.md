# Follow-up protocol for a solar ephemeris table

This additional workload was selected after the direct solar step showed
a large ratio and noisy controls in the [separation study](REPORT.md).
It has a different scientific output and a separate input partition.
It cannot replace any earlier result, count as a project vote or resolve
the unstable controls in the earlier experiment.

## Commit before measuring

* Use the [second NEOWISE sky region](https://nasa-irsa-wise.s3.us-west-2.amazonaws.com/wise/neowiser/catalogs/p1bs_psd/healpix_k5/year1/neowiser-healpix_k5-year1.parquet/healpix_k0=0/healpix_k5=1/part0.snappy.parquet)
  from the same observing year. Take the first 65,536 of 742,254 detections
  in physical file order with 117 distinct catalog MJDs. This partition
  was previously available in the project for other studies. It was excluded
  from the solar measurements above. A fresh download matched SHA-256
  `43df54dd7fc125f4f480fb55ac9325f9a7a7838590cfd05942b5049a198d79af`.
* Measure reading the timestamp column from warm local Parquet, creating
  original Astropy UTC Times, computing solar GCRS positions and returning
  an in-memory Astropy QTable with time, right ascension, declination and
  distance per detection. Include file open and close and complete scope
  lifetime. Treat catalog timestamps as in the [first study](METHOD.md).
  No source coordinates or source frame transforms enter this product.
* A and B run stock Astropy in two separate worker processes. C uses
  `rastropy.coordinates.get_sun` and `accelerate_time_scales()` in a third
  process. Use the same release wheel as the previous experiment, a single
  logical CPU and single numerical threads. Workers persist between rounds
  to reduce interpreter startup effects. Each timing opens a new file reader,
  constructs new objects and discards scope state. The persistent workers
  and the OS can still share warm runtime and filesystem caches.
* Warm each worker once with 1,024 detections and then check one full
  sample per arm. Capture dispatch on candidate admission only. Check the
  full output of every measurement against A, including time words,
  cache keys, metadata, column storage and warnings. Report peak process
  RSS including preparation, validation and allocator history.
* Run 60 rounds, grouped into ten blocks. Each block uses all six orders
  in a seeded shuffle. Keep all 180 timed observations. No outlier removal,
  early success stopping or automatic retries. Incomplete records cannot
  qualify. Each call to the worker has a 240-second timeout.
* For each ratio of medians use 100,000 paired round bootstrap resamples,
  with replacement, and the 2.5th and 97.5th percentiles. The order and
  resampling generators both use seed 262117. Require the entire A/B
  interval in [0.95, 1.05] and **both** A/C and B/C lower endpoints at
  least 100. This assumes exchangeable rounds on this host. The repeated
  workers, sky region, time correlation and workload selection limit any
  broader inference.

## Reproduce

Use the [uv environment](METHOD.md#reproduction-with-uv) and an available
logical CPU. Timing admission requires the locked CPython 3.12 runtime.
The scale accelerator delegates on 3.11 and 3.13. The portable tests
require matching science outputs and reject timing records from this fallback.
The [runner](../../../benchmarks/solar_ephemeris.py) requires
a new journal path. The [tests](../../../tests/test_solar_ephemeris.py)
use synthetic timestamps, inject bad results and generate an unstable
control.

```sh
uv run --locked --no-sync python -m benchmarks.solar_ephemeris fetch
uv run --locked --no-sync python -m benchmarks.solar_ephemeris run --cpu 2
uv run --locked --no-sync python -m benchmarks.solar_ephemeris audit
```

## Results

The [protocol and runner](https://github.com/BowangLan/rastropy/tree/4a208b505f9053d6e96b4180b984e0a58aa6acec)
were public before timing. All three initial records and all 180 timed
records matched the stock table and checked state. The timing run used
the same release wheel and CPU as the separation study. It ran to
completion in one attempt.

| Comparison | Median times | Ratio | Paired 95% interval |
|---|---:|---:|---:|
| Stock A / Stock B | 6,233.06 ms / 6,157.11 ms | 1.012× | 0.974–1.058× |
| Stock A / Direct | 6,233.06 ms / 23.48 ms | 265.41× | 242.60–288.81× |
| Stock B / Direct | 6,157.11 ms / 23.48 ms | 262.18× | 241.00–282.84× |

**The result did not qualify.** Both candidate comparisons cleared the
speed floor. The upper stock endpoint exceeded 1.05. The control limit
and planned sample count stayed fixed. Peak RSS was 194.4, 194.5 and
184.0 MiB for A, B and C. The experiment establishes neither stable
100× behavior across hosts nor performance on source-specific transforms.

To regenerate the [summary](ephemeris.json) from the [journal](raw/ephemeris.jsonl)
without downloading the source data, run the following from the repository root.

```sh
study=docs/benchmarks/development262
uv run --locked --no-sync python -m benchmarks.solar_ephemeris audit \
  --output "$study/raw/ephemeris.jsonl" | cmp - "$study/ephemeris.json"
```
