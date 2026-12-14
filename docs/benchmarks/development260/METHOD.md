# Timing survey timestamp exchange

## Reproduce

Use Linux with `taskset`, uv, Rust, Python 3.12 and several GiB of RAM.
Allow 511 MiB for the two local inputs. Choose a permitted core with
`--cpu`. Recordings require a fresh output path. From the checkout root run

```sh
uv sync --locked --python 3.12 --extra benchmark-data
uv run --locked --no-sync python -m benchmarks.time_text fetch
uv run --locked --no-sync python -m benchmarks.time_text run --tiers smoke --output benchmark-results/text-smoke.jsonl --cpu 1
uv run --locked --no-sync python -m benchmarks.time_text run --output benchmark-results/text.jsonl --cpu 1
uv run --locked --no-sync python -m benchmarks.time_text audit --output benchmark-results/text.jsonl
```

Only `fetch` needs network access after installation. [Data URLs and
SHA-256 digests](../../../benchmarks/time_objects.py) identify the exact
public files. The worker hashes the input and warms 512 rows outside timing.
These are warm local file measurements. They exclude process startup,
imports, downloading, the first leap table initialization and verification.

## Endpoint and inputs

For each prefix, read the time column, create UTC `Time` values, write
microsecond `%Y-%m-%dT%H:%M:%S.%fZ` timestamps with `strftime`, then parse
with `Time.strptime` and request `.iso` at the default millisecond display
precision. The [guide](../../time.md#parsing-and-formatting-numeric-timestamps)
shows a variation preserving six digits on display. The benchmark's last
two stages follow [SunPy's CDAWeb client](https://github.com/sunpy/sunpy/blob/v8.0.1/sunpy/net/cdaweb/cdaweb.py#L86-L109).
The complete sequence models an exchange between a producer and a reader.
It does not measure the network, an entire SunPy request or a scientific
analysis. Text exchange is lossy relative to the source Julian date pair.

| Source | Medium | Large | Super |
|---|---:|---:|---:|
| NEOWISE year 1, HEALPix k5 pixel 0 | 16,384 | 131,072 | 732,246 |
| Fermi LAT week 448 photon file | 16,384 | 131,072 | 1,048,576 |

* Read the stored [NEOWISE exposure midpoint](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html)
  as UTC MJD, in Parquet order, with a single-threaded Arrow reader.
  This preserves survey timing offsets and repeating exposure times. No
  scientific correction is applied. The largest tier uses the entire shard.
* Read the FITS EVENTS time field in file order with Astropy. Check TT,
  seconds and zero offset. Use `Time(MJDREFI, MJDREFF + TIME / 86400,
  format="mjd", scale="tt", precision=6).utc` with the two header values.
  See the [Fermi mission time convention](https://fermi.gsfc.nasa.gov/ssc/data/analysis/documentation/Cicerone/Cicerone_Data/Time_in_ScienceTools.html).
  The full file contains 3,776,789 events.

The sole primary measure is `file_to_iso` including scope entry and exit.
The read and conversion, formatting, custom parse, ISO display and the
combined parse-and-display times are explanatory. The worker also times a
separate `Time(text, format="isot")` with its own scope after the primary
clock stops. This alternative trailing-Z parser is excluded from the total.
No empty timing is subtracted. Peak RSS is the process high-water mark
through the primary stage. The journal also records the high-water mark
through the alternative parser and process CPU time for the primary stage.

## Acceptance and uncertainty

The [runner](../../../benchmarks/time_text.py) starts 20 fresh workers
per cell on a single logical CPU, sequentially. Thread limits are one
and `PYTHONHASHSEED=0`. The reference workers A and B never import
Rastropy. C uses `accelerate_time_strings` with stock Astropy classes.

Two untimed-for-inference workers A and C check agreement and exact
dispatch counts before six timed rounds. The order cycles through ABC,
BCA, CAB, CBA, ACB, BAC. No timed worker captures dispatch. Every worker
checks warnings and method restoration. Every record includes the source
and both parsed JD pairs, emitted string and display digests, layouts,
time format state, caches and counts of distinct serialized timestamps.
Compare each with A, including each parsing method separately. The methods
need not agree with each other below the printed resolution. A discrepancy,
a missing route, input drift or any worker failure stops execution.
Completed records are flushed and synced. No retry or outlier deletion.

The estimator is median(A) divided by median(C). Pair whole rounds in
all 6⁶ resamples with replacement, retaining order multiplicities. The
2.5th and 97.5th percentiles use linear interpolation. Repeat for A/B.
A cell qualifies only if the **primary** A/C lower endpoint is at least
100 and the entire A/B interval lies in [0.95, 1.05]. Smoke trials never
qualify. Six rounds on one host cannot capture machine variation, temporal
correlation or a population of users. No cell contributes a project to
the [whole-workflow target](../../workflow-mix.md).
