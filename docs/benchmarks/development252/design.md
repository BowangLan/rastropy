# NEOWISE exposure labels and Fermi arrival times

## Question and selection

How much does an ordinary `Time(...).tdb.mjd` expression gain on a
column of detections, and what happens when no timestamps repeat?
The [downstream survey](../development229/SURVEY.md) found 130 direct
`Time` calls across four projects. [Astropy's example](https://docs.astropy.org/en/stable/time/)
uses `times.tdb` before adding light travel time. [PINT's published
implementation](https://nanograv-pint.readthedocs.io/en/stable/_modules/pint/observatory.html)
uses `t.tdb` for its default conversion. Neither source provides an
estimate of workload prevalence.

[Mainzer et al.](https://arxiv.org/abs/1406.6025) describe NEOWISE.
We take [IRSA's public Year 1 single-exposure source table](https://irsa.ipac.caltech.edu/cloud_access/#neowise),
selecting order-5 sky partitions 0 through 5 by number. The benchmark
takes the file's original row order and projects just its `mjd` column,
without time cuts, sorting or duplication. The three samples overlap.

| Sample | Rows | Unique times | Source |
| --- | ---: | ---: | --- |
| Medium | 100,000 | 192 | Prefix of partition 0 after reading its column |
| Large | 732,246 | 309 | All of partition 0 |
| Super | 4,498,894 | 1,338 | Entire files 0–5 in order |
| Events | 32,768 | 32,768 | [Fermi week 448](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits) around 2017 January 1 |

We interpret NEOWISE catalog values as UTC labels, at the geocenter.
[IRSA's timing note](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html#mjd)
gives a physical midpoint offset of about 1.57 ± 0.25 seconds for these
early data. We deliberately preserve the published labels. This exercise
does not correct the offset, compute spacecraft positions, propagate
photons to the barycenter or fit a source model. The Fermi negative
control uses [mission elapsed seconds](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
with the TT reference from the EVENTS header and Astropy TimeDelta.
It uses zero-based rows 2,213,927 through 2,246,694 inclusive.

## Treatments

* A and B independently read, construct, convert and materialize the
  result with the original Astropy code.
* C changes the `Time` import to `rastropy.time`.
* D uses Astropy's original imports in `accelerate_time_scales()`.
  Each time window from read completion to final output includes scope
  entry and restoration.
* E uses `numpy.unique(..., return_inverse=True)` on the single input
  column before calling Astropy, and expands only the final MJD output.
  It is a useful optimized baseline for a numerical column. E requires
  a different program and omits the full-length Time objects. It gets
  no separate input or conversion comparison.

The primary window is a fresh file open through a resident float64
TDB MJD array, including PyArrow projection and concatenation or FITS
field reading. A second window starts when data are in memory.
Nested timers isolate I/O, input preparation and first `.tdb` access.
The latter excludes MJD output, scope entry and exit. Repeated calls
use independent objects. No reuse of Astropy's scale cache across trials.
Costs exclude process startup, imports, downloads, validation, subsequent
science processing and output writes. Expect warm filesystem caches.

## Admission and measurements

The wheel, files and source are hashed. A separate [oracle](oracle.py)
projects the expected fields with lower-level operations. An unpatched
reference process runs without importing Rastropy. A candidate process
checks C, D and E. Every run requires exact digests for both source
words, both destination words, the calculated offset and the public
output. E's compact intermediates are expanded after the timer for
validation. Warnings or state mismatches stop the experiment.
A Python profiler in candidate gate calls and measurement warmups
checks native entries independently of dispatch notes. On Fermi the
index should decline, and the scale route must remain inactive.

The [driver](experiment.py) pins one CPU and sets numerical thread
counts to one. Each case runs a full untimed warmup per role followed
by ten rounds. The five treatments follow a shifted and reversed
Williams design, balancing slot and adjacent treatments. The complete
run has 20 warmups and 200 measured calls, with monotonic wall times,
process CPU times and cumulative process peak RSS. Timing aborts are
retained. An incomplete run earns no results. The order, comparisons,
raw admission evidence and analysis are sealed before measurement.

For each window report ratios of medians. Draw 20,000 paired resamples
of ten whole rounds with NumPy seed 252 and report 2.5 and 97.5
percentiles. A direction requires the stock A/B median within [0.95,
1.05], a comparison interval excluding 1 and an absolute median
departure from 1 greater than both 0.05 and twice the A/B departure.
The 100× screen applies only to A/C and A/D, requiring the entire
A/B interval in [0.95, 1.05] and a speed interval lower endpoint at
least 100. All intervals are descriptive, without simultaneous
coverage guarantees. One host, a small number of rounds, overlapping
samples and warm caches restrict extrapolation. Report all windows.
No window changes the [ten-project score](../../workflow-mix.md).

## Integration status before timing

One legacy binning guard comparison in the full suite changed byte 22
of the processor-state key. The diagnostic controls and the complete
failure remain in the archive. The reference and candidate time
comparisons, package checks, capacity tests, compiled-code probes,
upstream checks and the dedicated suite passed. The experiment
measures these time operations only. Running `verify.py --strict-suite`
separately requires a passing full suite and must exit nonzero for
this archive. The timing verifier checks the exact failing identity
and records the full test status. It cannot grant release qualification.
