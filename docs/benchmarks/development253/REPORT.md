# Converting an exposure catalog to TDB Modified Julian Dates

On 4,498,894 NEOWISE detections with 1,338 distinct timestamps, the
median time from opening six local Parquet files to producing a float64
TDB MJD column fell from **98.49 seconds to 0.554 seconds**. This
sample passed the prespecified 100× threshold and stock repeatability
check. The 32,768 distinct arrival times from Fermi showed no measurable
gain. Repetition matters far more than the row count alone.

[Interactive results](timings.html) · [All timings and controls](METRICS.md)
· [Machine-readable audit](AUDIT.json) · [Reproduction](REPRODUCE.md)

## How to use it

```python
from rastropy.time import Time

def tdb_column(mjd):
    return Time(mjd, format="mjd", scale="utc").tdb.mjd
```

To keep the Astropy import in an existing program, use the public scope
around construction and both property reads.

```python
import rastropy
from astropy.time import Time

def tdb_column(mjd):
    with rastropy.accelerate_time_scales():
        return Time(mjd, format="mjd", scale="utc").tdb.mjd
```

The code interprets the recorded catalog labels as UTC at the geocenter.
See the [selection rationale and source links](design.md) for the
published NEOWISE timing offset. No midpoint adjustment, light travel
correction or orbital extrapolation is performed here. The Fermi
control starts with elapsed seconds and a split TT epoch from FITS.

## Ten paired rounds against Astropy 7.2.4

The primary timer covers reopening warm local files, projecting the
time column, constructing a fresh Time object, converting its scale
and producing the full numerical output in original order. The scoped
timer includes entering and restoring the scope. Intervals are the
2.5th and 97.5th percentiles of 20,000 paired round resamples.

| Detections or events | Stock median | Direct import | Ratio and 95% interval | Stock repeat interval | Passes 100× |
| --- | ---: | ---: | ---: | ---: | --- |
| 100,000 NEOWISE | 2.209 s | 18.40 ms | 120.1× [103.9, 132.0] | 0.831–1.082 | No |
| 732,246 NEOWISE | 15.434 s | 48.13 ms | 320.7× [270.9, 356.7] | 0.964–1.081 | No |
| 4,498,894 NEOWISE | 98.487 s | 554.24 ms | 177.7× [158.4, 203.1] | 0.967–1.044 | Yes |
| 32,768 Fermi | 636.60 ms | 636.68 ms | 1.000× [0.942, 1.111] | 0.928–1.167 | No |

A pass requires a speed interval entirely at or above 100× and a
stock repeat interval entirely within 0.95–1.05. Only the largest
sample passed. On that sample the scoped form took 541.65 ms for
181.8× [164.5, 203.7]. The two interfaces were indistinguishable
under the direction rule. With the column already resident, direct
import reached 214.3× [197.5, 233.8]. Timing only first access to
`.tdb` gave 347.1× [299.9, 375.1]. The three timers overlap.

A strong alternative for this one-column task uses NumPy to collapse
duplicate values, Astropy to convert unique times and inverse indices
to expand the final column. That program took 842.94 ms on the
largest case. The direct import was 1.52× [1.26, 2.02] faster than
this alternative while still producing full-length Time objects.
The majority of the gain over ordinary Astropy comes from evaluating
repeated dates once.

## What changed since development 252

Rust now uses a single pass for direct MJD input, two-byte exposure
labels, a cache that compares both Julian-date words, a single pass
to expand all three converted fields and a native float MJD output
path. The existing Astropy conversion chain and format cache remain
in use. [Domain and fallback rules](../../time-scales.md#modified-julian-dates)
describe which arrays and subformats can use each operation.

The [separate comparison](METRICS.md#direct-comparison-with-development-252)
runs two previous-wheel workers and one current-wheel worker serially
for twelve paired rounds. Across the largest sample, previous medians
were 898.8 and 919.6 ms. The new median was 459.8 ms. The two old/new
ratios were 1.95× [1.68, 2.19] and 2.00× [1.72, 2.31]. The first old
worker measured 275.6 ms for construction, 418.7 ms for conversion
and 116.0 ms for output. New medians were 108.3, 208.2 and 63.3 ms.
These are separate runs from the primary study. Phase medians need
not sum to the total median.

**Smaller output arrays can regress.** At 100,000 rows MJD output
alone rose from 0.27 to 0.60 ms, while the full expression improved
from 17.47 to 13.91 ms. At 732,246 rows output was slower against
one old worker and inconclusive against the other. The two old
workers disagreed too much for a direction on that sample's total.
Fermi totals were inconclusive against both. No inference about
other hardware, sizes, cold reads or timing models follows from
these measurements.

## Correctness and unresolved gaps

* Every complete trial matched six array digests and the input digest
  against [the oracle](oracle.py). The [driver](experiment.py) also
  checks type, warnings, caches, shape, observer, masking, writeability
  and scope restoration. The [independent audit](verify.py) verifies
  the order, timing boundaries, identities, controls, raw observations
  and [premeasurement manifest](raw/plan.sha256). There were 200 primary
  and 144 two-wheel measured calls.
* The [proof notes](PROOF.md) separate 88 solver obligations, assumptions
  about arithmetic and deterministic row conversion, and empirical
  comparisons of Python and native behavior. Universal compiled or
  Astropy equivalence remains open.
* The [integration report](INTEGRATION.md) records one full-suite
  x87 state failure, two upstream default-profile deadlines and
  independent follow-up checks. The [strict integration check](raw/strict.log)
  fails. This remains a development build.
* The [inventory](../../api-inventory.md) contains 42 guarded native,
  29 partly native and 32 reference entries. The [public sample](raw/recurrence.json)
  covers names at 2,581 of 2,848 static sites. These counts do not
  establish 80–90% native function coverage. The three NEOWISE samples
  overlap. No complete project earns a vote, leaving the
  [engineering score](../../workflow-mix.md) at **0 of 10**.
  The fraction of astronomers' workflows at 100× remains unknown.
