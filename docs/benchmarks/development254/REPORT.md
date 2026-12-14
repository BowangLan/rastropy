# Barycentric arrival times and apparent sidereal time

On **1,048,576 NEOWISE detections with 482 distinct timestamps**,
the median time from opening local files through producing barycentric
arrival MJD was **252.15 s in Astropy, 0.724 s in Rastropy and 0.457 s
in scoped Astropy**. All methods retained each source's direction.
The 100× qualification for the complete calculation remains open.
The independent stock repeat interval reached 1.054×, above the
prespecified 1.05× upper limit. The separate follow-up sidereal
calculation passed the criterion at two sizes.

[Interactive results](timings.html) · [All comparisons](METRICS.md)
· [Machine-readable audit](AUDIT.json) · [Reproduction](REPRODUCE.md)

## File to arrival MJD

The timers include reopening the files, reading times and coordinates,
constructing the objects, calculating light travel time, adding it to
TDB and materializing MJD. Each pair divides the stock median by the
candidate median over ten rounds. Brackets show the percentile interval
from 20,000 paired bootstrap samples. The scope includes activation and
restoration around the computation.

| Input rows | Stock | Local import | Ratio [95% interval] | Scoped | Ratio [95% interval] | Repeat interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NEOWISE 32,768 | 7.383 s | 57.37 ms | 128.7× [95.2, 159.0] | 54.26 ms | 136.1× [91.1, 157.8] | 0.944–1.015 |
| NEOWISE 196,608 | 45.658 s | 171.33 ms | 266.5× [207.7, 347.4] | 170.95 ms | 267.1× [218.3, 317.0] | 0.975–1.090 |
| NEOWISE 1,048,576 | 252.145 s | 723.93 ms | 348.3× [315.8, 402.2] | 456.92 ms | 551.8× [463.3, 691.7] | 0.983–1.054 |
| Fermi 8,192 | 1.688 s | 1.745 s | 0.967× [0.917, 1.019] | 1.712 s | 0.986× [0.934, 1.057] | 0.955–1.045 |

**No primary result qualified.** The [premeasurement rule](design.md)
requires both a lower speed bound of at least 100× and a repeat
interval within 0.95–1.05. All NEOWISE sizes showed gains under the
separate direction rule. The Fermi control had no detectable gain.

At the largest size, the scoped form was 1.58× [1.23, 2.11] faster than
the direct import. The scope also covers split-day arithmetic inside
Astropy. These comparisons cannot isolate the effect of any single
kernel. The manually optimized NumPy and Astropy calculation took
690.89 ms. The scoped form was 1.51× [1.21, 1.93] faster than that
program. Its comparison with the direct import was inconclusive.
The manual program requires rewriting the observer calculation and
maintains a shorter input time object.

## Follow-up apparent sidereal time

The separate Greenwich angle calculation reused the time scale cache.

| NEOWISE rows | Stock | Local import | Ratio [95% interval] | Stock repeat interval | Qualified |
| --- | ---: | ---: | ---: | ---: | --- |
| 32,768 | 2.346 s | 5.51 ms | 425.7× [353.9, 464.7] | 0.939–1.053 | No |
| 196,608 | 14.344 s | 20.61 ms | 696.0× [659.6, 730.7] | 0.966–1.036 | Yes |
| 1,048,576 | 77.323 s | 54.53 ms | 1,418.0× [1,210.0, 1,518.9] | 0.968–1.022 | Yes |

Both entry points passed on the last two sizes. The scoped ratios
were 630.0× and 1,417.5×. Manual grouping was faster still for this
step, taking 35.05 ms at the largest size. The Fermi follow-up showed
no clear gain. These are warm follow-up measurements on the same
time objects. They cannot establish the cost of a cold first call.

## Using the two interfaces

For fixed-site observations, supply a scalar EarthLocation, aligned
UTC MJD and ICRS directions in degrees. This example returns the
barycentric arrival column and the follow-up Greenwich angle.

```python
from astropy.coordinates import SkyCoord
from rastropy.time import Time

def arrival(mjd, ra, dec, site):
    targets = SkyCoord(ra, dec, unit="deg")
    t = Time(mjd, format="mjd", scale="utc", location=site)
    delay = t.light_travel_time(targets)
    return (t.tdb + delay).mjd, t.sidereal_time("apparent", "greenwich")
```

Existing Astropy code can keep the original class. Each activation
restores the original method bindings when leaving the block.

```python
import rastropy
from astropy.coordinates import SkyCoord
from astropy.time import Time

def arrival(mjd, ra, dec, site):
    with rastropy.accelerate_time_scales():
        t = Time(mjd, format="mjd", scale="utc", location=site)
        delay = t.light_travel_time(SkyCoord(ra, dec, unit="deg"))
        corrected = (t.tdb + delay).mjd
    with rastropy.accelerate_time_scales():
        angle = t.sidereal_time("apparent", "greenwich")
    return corrected, angle
```

The [input contract](../../time-scales.md#observer-corrections)
details the fallback behavior. Rust indexes exact split dates, checks
additional pairs in full and restores the observer vectors in input
order. Astropy retains the coordinate frames and arithmetic for the
per-source projection. Source direction is never a grouping shortcut.

## Interpretation

The [design](design.md) follows [Astropy's time guide](https://docs.astropy.org/en/stable/time/)
and the operations in [Susie's timing routine](https://susie.readthedocs.io/en/latest/_modules/src/susie/timing_data.html).
We used real NEOWISE and Fermi directions and recorded time labels
with a fixed geocentric observer. This is a software comparison.
It omits the spacecraft orbit and the [known timing offset in early NEOWISE data](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html#mjd).
Use the actual observer, ephemeris and timing calibration for science.

The three NEOWISE prefixes overlap. The Fermi sample has a distinct
TT-based event time per photon. The sidereal timer starts after the
arrival calculation, with the existing scale caches. A single host,
warm file caches and ten balanced rounds constrain interpretation.
This recipe adds no votes to the [ten-project profile](../../workflow-mix.md).
No complete project currently qualifies for the 100× goal.

## Evidence and limits

* The [admission and timing records](raw/measure.jsonl) check 16
  float64 fields over every row against the [oracle](oracle.py).
  The separate [reference](raw/reference.jsonl) runs with no Rastropy
  import. [Candidate checks](raw/gate.jsonl) record both native entries
  and dispatch paths. The oracle shares ERFA and some Astropy helpers.
* The [proof obligations](PROOF.md) are conditional. The 120 solver
  checks cover the mathematical model. Compiled code, cache behavior,
  warnings, failure handling and scientific outputs have empirical tests.
* The [installation results](INTEGRATION.md) include 20,306 full-suite
  passes, 389 subtest passes and two skips checked in a separate CCDProc
  environment. An isolated [processor-state check](raw/current.log)
  failed. The [strict audit](raw/strict.log) retains the failure.
* [Downstream checks](CALLS.md) cover 128 names representing 2,659
  of 2,848 recognized source locations across ten releases. Of these
  names, 109 have shared bindings. Site counts describe the selected
  code and give no runtime or population weights.
