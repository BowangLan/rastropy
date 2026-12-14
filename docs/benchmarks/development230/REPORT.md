# Exporting a masked survey catalog

The Rust encoder cut the median time to export **2,475,295 ZTF
observations from 141.33 s to 1.05 s**. The 134× point estimate has a
paired 95% interval of 88.8–152.6×. In a separate 131,072-row test,
writing and immediately reading a file took **0.55 s versus 7.57 s**.
That result includes Astropy’s ECSV reader.

**No case cleared the strict 100× screen.** At the two smaller sizes
the export interval cleared 100× but the Astropy control interval fell
outside the ±5% stability window. The largest size passed that stability
check but the lower speed bound fell below 100×. No full project earns
a vote from these component results. The [engineering profile](../../workflow-mix.md)
still has **zero of ten** qualified projects and needs nine. The
[API inventory](../../api-inventory.md) now has 34 guarded, 18 partial
and 51 reference entries among 103 selected names.

[Usage](../../ecsv.md) · [Times and intervals](METRICS.md) ·
[Interactive results](timings.html) · [Proof obligations](PROOF.md) ·
[Reproduction](REPRODUCE.md) · [Raw observations](raw/) · [Audit](AUDIT.json)

## Why this case matters

[Astropy’s ECSV guide](https://docs.astropy.org/en/stable/io/ascii/ecsv.html)
shows masked tables, both missing-data conventions and readback.
The [JWST white-light pipeline](https://jwst-pipeline.readthedocs.io/en/1.20.2/_modules/jwst/white_light/white_light_step.html)
writes a result catalog with this API. The [JWST alignment step](https://jwst-pipeline.readthedocs.io/en/1.18.x/_modules/jwst/tweakreg/tweakreg_step.html)
also offers ECSV for source catalogs. Neither pipeline was timed here.
The [ten-release study](../development229/SURVEY.md) excludes many methods
called on instances. A [follow-up scan](incidence.py) of those same
1,060 files found [four reads and zero writes](raw/incidence.json)
with a literal ECSV format keyword on an attribute call. Inferred formats,
variable arguments, examples outside that sample and analysis scripts
can escape the scan. Neither result gives a population frequency.

The [profile](raw/profile.log) attributed 13.97 of 15.25 instrumented
seconds to the scalar string loop. Two uninstrumented exports took
6.30 and 6.33 seconds. Masked scalar access accounted for much of the
cost. The new path avoids per-cell Python scalar access for the body
while retaining the original header and destination handling.

## Data and outcomes

The [source](https://irsa.ipac.caltech.edu/cloud_access/index.html)
is Zwicky Transient Facility public release 24, light curves, HATS order
3, pixel 558, part 0, first Parquet row group. The [file identity and
URL](../../../benchmarks/ztf.py) are pinned. The [extraction](input.py)
retains all visits of each object row with at least one usable visit.
A visit passes when hmjd, mag and magerr are finite, magerr is positive
and catflags is zero. This benchmark choice is not a survey quality
recommendation. Failed measurements receive masks on both float32
magnitude columns. The other fields are int64 object ID and int8 filter
ID. The two smaller cases use prefixes in source order. The three sizes
share observations. No repetition or resampling inflated the catalog.

| Rows | Masked visits | Default bytes | Astropy | Rastropy | Median ratio |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 131,072 | 14,898 | 4,915,994 | 6.364 s | 26.43 ms | 240.79× |
| 524,288 | 71,767 | 19,488,167 | 27.383 s | 113.62 ms | 241.00× |
| 2,475,295 | 435,116 | 90,441,349 | 141.329 s | 1.053 s | 134.17× |

The [7.2.4 oracle](oracle.jsonl) and a separate
[Astropy 8.0.3 run](raw/modern.log) produced matching sizes and SHA-256
for each default catalog. All timed outputs matched the pinned 7.2.4
oracle for their case. The 8.0.3 check establishes neither compatibility
of the package with Astropy 8 nor a paired speed result against that version.

The [alternate convention](data_mask.py) stores the data beneath masks.
At 131,072 rows this expands the file to 6,684,608 bytes. The Astropy
median was 1.439 s, with a 39.27 ms candidate median. Treat the 36.64×
ratio as **inconclusive** because repeated Astropy runs differed by
11.4% at the median. This cheaper reference path illustrates how strongly
the result depends on the chosen representation. Its preflight recovered
the original bytes, including those beneath the masks.

## Timing boundaries and noise

The [main driver](../../../benchmarks/ecsv.py) measures a complete public
write into a new StringIO, including its construction, the temporary scope,
header work, body and getvalue. The candidate uses the local Table.
The [file workflow](roundtrip.py) uses the original Table in all roles,
with a scope for the candidate. It overwrites a local file and immediately
reads it, including file open and close. The OS can cache the data.
Neither benchmark measures network access, Parquet preparation, forced
durability or input construction. Collection before each call, output
fingerprints, state checks and preflight are outside the clock.

Each round contains Astropy, a second identical Astropy control and the
candidate. All six permutations occur once. In the main benchmark, two
workers run three rounds each, pinned to CPUs 1 and 2. Each warms 8,192
rows per role and checks full candidate output and dispatch before timing.
The two follow-ups use one worker each and warm the full case on all
three roles. Numerical libraries are limited to one thread. The shared
host also ran tests and compilation. Processor affinity cannot remove
memory pressure, scheduling noise or competing workloads. There were no
outlier deletions, rerolls or missing rounds.

The ratio is the first reference median wall time divided by the
candidate median. The A/A control compares the two reference medians.
The [verifier](verify.py) resamples complete paired rounds 10,000 times
with NumPy seed 230, within each worker, and takes the 2.5th and 97.5th
percentiles. The exploratory screen requires a control median within 5%
of one, a speed effect exceeding both 5% and twice the control deviation,
and an interval on the appropriate side of one. This report additionally
requires the whole A/A interval within 0.95–1.05 and a lower speed bound
of 100 for the strict timing screen. These are small samples on one host.
Repeating sizes cannot substitute for independent project coverage.
