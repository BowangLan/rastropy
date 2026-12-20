# How much does FITS close contribute to the LAT job?

This follow-up to the [EarthLocation study](../development363/README.md)
keeps the [same example](../../../examples/fermi_earth.py), files,
intervals and output schema. We compare the original, the previous
coordinate optimization and the new field gather on one machine. A
speedup from a different run is never the denominator. This is a single
spacecraft workflow and four related inputs, outside the ten-project count.

## Inputs fixed before the comparison

The [NASA Fermi LAT weekly archive](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/)
supplies nine unmodified spacecraft tables. The
[input manifest](../development363/inputs.json) pins sizes and SHA-256.
The [file groups](../development363/stage.py) overlap by design.

| Tier | FT2 input | Rows | Files | Rounds |
|---|---|---:|---:|---:|
| Standard | Week 510, ordinary cadence | 17,061 | 1 | 40 |
| Medium | Week 500, one second | 509,780 | 1 | 30 |
| Large | Weeks 500–503, one second | 2,042,312 | 4 | 20 |
| Super | Weeks 500–507, one second | 4,076,144 | 8 | 20 |

Each row has 164 bytes in 31 fields. The [independent reader](storage.py)
parses the fixed unscaled binary layout from the header and hashes each
field at its byte offsets. The run must recover all 279 digests in
[fields.json](fields.json) before timing. An independent
[ERFA reference](../development363/reference.py) checks the interval order
and gaps, WGS84 conversion using the stored geographic fields, Cartesian
bytes, radius residual under two metres and the big-endian five-column
payload. Output file digests were locked in the
[earlier trial](../development363/expected.json). Radius provides a
cross-check, as the inertial position uses different axes.

## Five arms

Each tier has five separate long-lived workers pinned to the same logical
CPU. Only one runs at a time. Stock and repeat run Astropy without
importing Rastropy. The others use a release wheel in a separate import
directory. The scopes enclose the **same** example function.

| Arm | File handling | Earth-fixed conversion |
|---|---|---|
| Stock | Astropy | Astropy |
| Repeat | Astropy, independent process | Astropy |
| Geodetic | Astropy | `accelerate_geodetic()` |
| Close | `accelerate_fits_close()` | Astropy |
| Both | `accelerate_fits_close()` | `accelerate_geodetic()` |

[run.py](run.py) checks process identities, runtime flags, source and
wheel digests, imports, reference module hashes, input integrity and
restoration of the affected bindings. One warm-up per arm and tier traces
the operations. Close and Both must gather exactly once per file in each
of two passes. Geodetic and Both must perform exactly one native conversion
in the job. Dispatch recording is disabled for measured visits.

## What is timed

1. **Full job** is the primary clock. It includes entering and leaving the
   scopes, reading and closing every FITS file, verifying metadata,
   promoting coordinates, validating times, concatenating weeks, converting
   coordinates and writing a fresh FITS table. Imports, startup, downloads,
   cleanup of the output and result checks are excluded. This is a warm
   filesystem workload without forced disk sync.
2. **EarthLocation** is a nested clock around `locate` with all arguments
   prepared by the job. It includes the same ellipsoid selection in each
   arm. It is part of the job duration.
3. **HDUList.close** is a [separate replay](close.py) immediately after
   output validation and collection. Open one input at a time with
   `memmap=True`, load data, keep the column definitions, touch mapped
   pages and hold only a weak reference to the record. Measure only
   `hdus.close()` and sum those times over the files. Scopes are already
   active. This isolates the method without wrapping the live job's close.
   Do not add or subtract this clock from either of the others.

Record elapsed and process CPU nanoseconds and the worker's Linux lifetime
peak RSS including imports and validation. Retain individual close
durations. After **every** job require the correct arguments, output
ownership, aliases, shape, strides, metadata, units, position bytes, table
payload and entire file. After **every** isolated close check original
column identities, closed file, cleared mapping, dead record, 31 distinct
array ranges, writable owners, exact dtypes, shapes, flags, strides,
formats, units and all raw field bytes. Warnings or drift invalidate the
run. See [domain, proof obligations and open gaps](PROOF.md).

## Pairing and decision rule

The [schedule](study.py) shuffles labels and the ten row orders in each
balanced block using seed 3642026 plus the zero-based tier index.
Each arm occupies each position twice. Every ordered pair of different
arms occurs twice as neighbors within rows. Every round contains all five
arms. No trimming, best-of selection, adaptive stopping or timing retries.
A failed download before timing may be retried with identical checksums.

Use the median of per-round stock/candidate wall-time ratios for each of
Geodetic, Close and Both. Report stock/repeat separately. Also report
Geodetic/Both for the incremental effect on the full job. Resample intact
rounds 10,000 times using NumPy's default generator, seed 3642026 for each
tier, and give the 2.5th and 97.5th percentiles of the medians. Times are
medians per arm. They need not divide to the paired estimate.

For each clock withhold speedup claims unless the entire stock/repeat
interval lies in [0.95, 1.05]. Call a result faster for a median above
1.05 and lower endpoint above 1, slower below 0.95 with upper endpoint
below 1, and otherwise inconclusive. Report CPU and peak memory alongside
wall time. These intervals describe repeat variation on one machine.
Serial dependence, multiple comparisons, overlapping inputs, system
configuration and the workload mix limit generalization.

## Reproduce

Use a clean Linux x86-64 checkout of the measured revision with Rust, uv,
curl, taskset and unzip. The script builds once, stages all nine files,
checks the independent references, then runs all four tiers in the order
above. Set `EARTHLOCATION_DATA` to a local directory containing the exact
filenames to reuse the downloads.

```sh
out=$(mktemp -d)
bash docs/benchmarks/development364/measure.sh "$out/run"
ls "$out/run/records"
```
