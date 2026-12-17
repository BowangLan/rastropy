# Kepler event lists and time windows

This is a targeted study of [time-based access](https://docs.astropy.org/en/stable/timeseries/data_access.html)
and [lists of keys](https://docs.astropy.org/en/stable/table/indexing.html).
These trials share an implementation and data. They supply no new votes
in the ten-project workflow mix.

## Data and timed work

The [MAST file manifest](../development215/notebook/data.json) identifies
17 Kepler-69 long-cadence light curves by SHA-256. Keep every finite TIME,
including flux NaNs and nonzero quality flags. Use JD 2454833 and the
offset as separate TDB parts. Event definitions follow table 2-3 of the
[Kepler Archive Manual](https://archive.stsci.edu/kepler/manuals/KDMC-10008-003-Archive_Manual.pdf#page=18).
The archive supplies the flags. This benchmark does no cosmic-ray detection.

* **medium** and **large** retrieve complete TimeSeries rows by a list of
  exact times with the aperture cosmic-ray bit (128). Five quarters give
  661 requests in 18,758 rows. Seventeen give 2,088 in 66,388. The index
  and scalar list exist at entry, as for a second stream of known event times.
  Check the result independently against directly flagged rows.
* **super** retrieves row numbers for 1,024 distinct randomly ordered
  timestamps in a simulated 16,777,216-event TAI stream with 1 ms spacing.
  Use a fixed seed. Check against the sampled positions. This isolates
  sparse access to an existing large index and requires several GiB during setup.
* **windows** uses the 17 quarters as nominal long-cadence bins with
  the files' TIMEDEL of 0.02043359821692 d, centered on TIME. For each of
  465 reaction-wheel desaturation flags (32), find bin starts within half
  a day on either side, inclusive. Include gathering the matching cadences
  and returning first and last index, count and cadence sum. Check each
  against a full Boolean scan. This measures bin starts, not bin overlap.
* **export** reads all FITS products, constructs the series, selects flags,
  builds the event list, retrieves rows and writes a new ECSV file. Require
  identical bytes. A separate direct-mask arm takes advantage of known
  row alignment and omits the event list and search. Prefer it when possible.

## Protocol fixed before measurement

From a clean checkout on Linux x86-64 with Rust and uv, run for each task

```bash
study=docs/benchmarks/development303
bash "$study/measure.sh" medium "$(mktemp -d)"
```

Use the release wheel, locked CPython 3.12.16 environment, one logical CPU
and single-thread numerical backends. Compare unmodified Astropy 7.2.4,
a second copy of that call and the same code inside `accelerate_index_lookup()`.
Include scope entry and exit. Collect dispatch only during one discarded
warm-up per arm. Run two shuffled copies of all orderings of the three
arms, or three randomized balanced four-arm blocks for export. Rebuild
scalar keys between visits. Index construction is timed only for export.
File reads use the normal OS cache. Imports, downloads, GC before each
visit, validation and file deletion are outside the clock. Record process
CPU and elapsed nanoseconds, shared-process high-water RSS, data, source,
environment and native hashes. Reject warning, output or binding drift.

Use median paired stock/scoped elapsed ratios with percentile intervals
from 10,000 bootstrap resamples of the 12 rounds, seed 3032026. Treat
a stock/repeat 95% interval extending outside [0.95, 1.05] as unstable.
Otherwise require a lower bound of at least 100 for a 100× result. Call
a gain when median > 1.05 and lower bound > 1, or a regression when median
< 1/1.05 and upper bound < 1. Other cases are inconclusive. No outlier
removal. Intervals describe within-run variation only. The five jobs use
separate runners and can have different CPUs.
