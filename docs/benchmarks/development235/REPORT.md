# Fermi LAT arrival times across the 2016 leap second

For all 3,776,789 photons, the initial median for reading the
FITS event fields, converting to UTC and making the Gammapy
selection fell from **4.56 to 1.40 seconds**. Converting an already
prepared TT time array to UTC took 2.14 seconds with Astropy and
89 ms with Rastropy. These operations overlap. The file workflow
includes the conversion.

[Usage](../../time-scales.md) · [Paired results](METRICS.md) ·
[Interactive results](timings.html) · [Correctness](PROOF.md) ·
[Replay](REPRODUCE.md) · [Initial audit](AUDIT.json) ·
[Separate confirmation](CONFIRMATION.json)

## Why this workload

[Astropy's time guide](https://docs.astropy.org/en/stable/time/index.html)
describes time scales and two-part Julian dates. The [public source
survey](../development229/SURVEY.md) counted 130 direct Time calls in
four projects and 23 TimeDelta calls in three. [Gammapy's event
reader](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/io.py)
adds elapsed seconds to a time reference from the FITS metadata.
[EventList](https://docs.gammapy.org/2.0.1/api/gammapy.data.EventList.html)
provides the interval selection. The benchmark uses installed Gammapy 2.2,
including its actual `time_ref_from_dict` and `select_time` methods.

The [Fermi LAT instrument study](https://arxiv.org/abs/1206.1896)
describes event processing. The [NASA field definitions](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
explain mission elapsed time. Our [week 448 photon data](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
span December 29, 2016 through January 4, 2017. The observed FITS
reference epoch uses the TT scale, MJD parts 51910 and
0.00074287037037037. The original EVENTS header and data checksums
both passed. The [profile](raw/explore.log) showed substantial cost in
time preparation as well as ERFA's TAI-to-UTC conversion.

## What changes

Rust batches all six directed conversions between UTC, TAI and TT
for supported time arrays, including three iterations of the inverse
UTC calculation and final date normalization. It queries the active
ERFA leap table by day. A second numerical routine accelerates
two-part addition, splitting and division by seconds per day. Astropy
retains public time construction, units, scale caching, masks, formats
and unsupported inputs. Apply the [time scope](../../time-scales.md)
to original imports, or use `rastropy.time.Time` directly to enable
supported scale changes.

The [benchmark](../../../benchmarks/fermi_time.py) keeps the input
order and chooses nested samples around UTC midnight. Each file call
opens the original FITS file, reads the fields in use, computes TT and
UTC, builds an EventList with time, sky position, energy and two ID
columns, and selects events from 23:00 UTC up to but excluding 01:00 UTC around
New Year. The
output remains in memory. The study excludes process startup, download,
other LAT fields, calibration, plotting, file output and spectral fits.

## Initial six-round study

| Operation | 100,000 events | 1,000,000 events | 3,776,789 events |
|---|---:|---:|---:|
| Add elapsed seconds to epoch | 2.46× | 3.19×* | 3.44× |
| TT to UTC | 18.23×* | 24.60× | 24.13× |
| UTC to TAI | 8.90×* | 17.60× | 19.88× |
| FITS to selected events | 2.17× | 2.75× | 3.25× |

An asterisk marks an inconclusive exploratory comparison. All other
ratios passed the [exploratory rule](design.md). No A/A confidence
interval lay completely inside ±5% of equality in this experiment.
No lower speed limit reached 100×. The main measurements ran on
CPU 2 with one numerical thread. The full suite used CPU 0 at the
same time. Memory pressure, file cache, allocation and unrelated host
work can affect both roles. The [journal](raw/measure.jsonl) preserves
all 36 warmups and 216 timed calls across the three roles.

## Separate file-workflow confirmation

After both the installed test suite and the fresh preparation replay
finished, we ran a [second study](confirmation.md) on the three file
sizes. Each had 18 paired rounds with balanced role and size orders.
It used the fresh wheel installation. We keep these results separate
from the initial experiment. The [journal](raw/confirmation.jsonl)
contains all nine warmups and 162 timed calls.

| Input events | Astropy | Rastropy | Ratio | Paired 95% interval | A/A interval |
|---:|---:|---:|---:|---:|---:|
| 100,000 | 98.3 ms | 48.3 ms | 2.04× | 1.85–2.33 | 0.888–1.101 |
| 1,000,000 | 1.086 s | 0.309 s | 3.52× | 3.28–3.68 | 0.952–1.018 |
| 3,776,789 | 4.421 s | 1.440 s | 3.07× | 2.90–3.24 | 0.960–1.065 |

All three met the exploratory rule. Only the million-event sample
kept its entire control interval inside ±5%. No speed interval reached
100×. The whole week had a lower median speed ratio in this study
than in the initial measurement. This limits the precision of an
estimate for a new run on this host.

The [independent statistical check](crosscheck.py) grouped each journal
by round and recomputed medians and bootstrap intervals with scalar
statistics. It verified [all 378 measured trials](raw/crosscheck.log).
The [151 audit tests](raw/testaudit.log) include changes to timing,
ordering, output hashes, identity, dispatch, event fields and controls.
The measurements describe warm, local file access on this host.

## Evidence and remaining limits

* The original and accelerated observations agreed at all three sizes.
  The [raw FITS calculation](raw/oracle.json) found 15,422 events in
  the same two-hour window in each sample. The maximum discrepancy
  when mapping any two-part date back to mission seconds was below
  20 picoseconds. The separate comparison against Astropy required
  exact component bytes. The data contain no photon inside the added
  second itself. Synthetic leap-second tests cover that boundary.
* The [installed suite](raw/complete.log) passed 15,716 tests and
  389 subtests with 11 warnings. The [focused tests](raw/focus2.log)
  passed 689 cases including 234 new time-scale cases. All 179
  [Rust tests](raw/rust.log) passed. The same 12 upstream modules
  produced 921 passes, 23 skips, one deselection and nine expected
  failures both [before and during acceleration](raw/upstream.log).
  The [previous processor-state failure](../development233/PROOF.md#full-suite-failure-retained)
  did not recur here. Its cause remains unresolved.
* The [second wheel build](raw/rebuild.json) from the source archive
  reproduced all 64 installed package files. A [fresh replay](raw/replay.log)
  regenerated all 12 reference and candidate observations. The
  [bounds checks](raw/proof.json) cover indexing, normalization and
  iteration range under stated assumptions. General equivalence remains
  unproved.
* The fixed [API inventory](../../api-inventory.md) now has 37 guarded
  native, 22 partial and 44 reference entries. These counts measure
  selected interfaces. There are no population weights for common
  astronomical tasks here. The [ten-project profile](../../workflow-mix.md)
  uses a full H.E.S.S. Crab spectral analysis for Gammapy. This event
  selection cannot qualify that project. **Zero of ten projects** have
  verified the target. Nine are required by the engineering profile.
