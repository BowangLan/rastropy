# Sky coordinates from event tables

[Usage](../../coordinate-batches.md#table-and-fits-columns) ·
[Timings](METRICS.md) · [Interactive comparison](timings.html) ·
[Parity and limits](PROOF.md) · [Reproduce](REPRODUCE.md) ·
[Audit](AUDIT.json) · [Initial timings](initial/METRICS.md)

## Findings

On one million interleaved float64 rows, constructing the original
SkyCoord took 55.29 ms with Astropy and 17.88 ms with the corrected
wheel. The measured gain was **3.09×** with a paired 95% interval of
2.68–3.87×. An alternative using an explicit ICRS frame took 35.39 ms.
The million-row float32 table lookup and cone cut was inconclusive.

With 30,129 actual Gammapy events, computing offsets from the telescope
pointing took 10.62 ms with Astropy and 8.93 ms with Rastropy. The
ratio was **1.19×** with an interval of 1.09–1.31×. Constructing directions
alone measured 1.85×, but the two reference medians differed by 8.4%.
Neither the in-memory Crab-region selection nor the file-to-selection
workflow passed the faster screen. The latter measured 96.61 and 92.91 ms.
These short measurements do not justify extrapolation to full spectral
analysis or a general FITS speedup.

The **SDSS file-to-selection** measurement took 4.433 s with Astropy,
0.256 s with Rastropy and 0.652 s with a NumPy loadtxt control.
That gives **17.31×** versus Astropy, with a paired 95% interval of
15.92–18.49×. Peak process memory fell from 547.7 to 203.8 MiB.
This combines fixed-width gzip reading with the new constructor and
the selections. It cannot isolate the constructor's contribution.
The earlier 19.01× point estimate failed the duplicate-reference check.

Five of 14 final cases passed the faster screen and nine were inconclusive.
None met the 100× threshold. In particular, the largest contiguous case
measured 7.00× with 12.6% A/A drift. The largest interleaved constructor
measured 2.43× with 13.1% drift. Both exceed the allowed drift.

The [first implementation](initial/AUDIT.json) used a strided Rust
validation pass followed by a second gather. This caused a clear
regression at 100,000 interleaved float64 rows, with a 0.45× ratio.
The corrected implementation gathers into owned output buffers, then
validates contiguous words before transferring angular metadata.
The repeated 100,000-row comparison measured 1.66× with an interval of
1.58–1.88×. The initial and final matrix runs took place at different
times. Compare each wheel against the reference in its own experiment.

## Selection and coverage

[Astropy's SkyCoord interface](https://docs.astropy.org/en/stable/api/astropy.coordinates.SkyCoord.html)
and the [Gammapy data guide](https://docs.gammapy.org/2.0/user-guide/dl3.html)
motivated using named table coordinates. In the
[public EventList source](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/data/event_list.py#L257-L281),
`radec` calls SkyCoord directly on two table columns. The
[Gammapy paper](https://arxiv.org/abs/2308.13584) describes the package
and its applications. API behavior here was tested against pinned
Astropy 7.2.4 and Gammapy 2.2. The linked documentation explains the
workload choice. The exact versioned installations supply the oracle.

* Four [H.E.S.S. public test observations](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/)
  are drawn from the [collaboration's FITS release](https://arxiv.org/abs/1810.04516).
  The [local input record](../../data-discovery/gammapy-input146/README.md)
  retains attribution and provenance. A strict 0.2° cut around
  (83.63°, 22.01°) selected 313, 350, 250 and 218 events, totaling 1,131.
  These are geometrical cuts, with no background estimate or claim of
  source identification.
* The [SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  contributes 105,783 observed rows. Reading the full compressed file and
  extracting RA, declination and redshift selects 3,985 objects within
  10° of (180°, 30°), including 972 with z > 2.
* The synthetic catalogs have 100,000, 1,000,000 and 4,194,304 rows.
  They draw clustered directions about randomly distributed field centers,
  using fixed seeds. They are scale tests with controlled FITS-like layouts.
  They do not simulate the event rate, calibration or selection function of
  any instrument.

This widens the input domain for an existing entry in the
[API inventory](../../api-inventory.md). The tally remains 32 guarded,
17 partial and 54 delegated out of 103. Counts of APIs, tests, cases and
projects have different denominators. Each complete project can contribute
at most one vote in the [published selection rules](../../workflow-mix.md).
**Zero of ten** projects currently qualify at 100×. The engineering goal
requires nine, and population-weighted coverage remains unknown.

## Measurement design

The final campaign ran one timing group at a time on CPU 1 with single
thread settings for BLAS, OpenMP, NumExpr and Rayon. Other cores ran
tests and builds on the same shared machine. CPU affinity does not isolate
memory bandwidth, the host scheduler or the file cache. The earlier survey
used CPU 0 concurrently with the earlier scale campaign on CPU 1. No
automatic retries, pooling between wheels or selection of the faster
trial. Imports, dependency resolution and synthetic data generation are
outside the timed regions.

| Scope | Inputs and included work | Control |
| --- | --- | --- |
| Directions, offsets, cone | Four in-memory EventList objects. Each timed call computes one property or cut on all four observations, including one scope entry and exit | Duplicate original implementation |
| File → cone | Read four local gzip FITS files with EventList.read, then construct and cut. Repeated reads use the OS cache | Duplicate original implementation |
| SDSS | Predeclared fixed-width schema. Decompress, read three named columns out of 74, construct coordinates and apply both selections. The candidate combines Rastropy Table.read and SkyCoord | NumPy loadtxt, then a Table and the ordinary constructor |
| Contiguous f32 | Big-endian labeled columns, stride 4 bytes. Direct constructor with an explicit degree unit | SkyCoord from an explicit ICRS frame |
| Interleaved f64 | Big-endian records with 40-byte stride. Same direct constructor | Same explicit frame |
| Interleaved f32 + cut | Big-endian records with 28-byte stride. Resolve names with guess_from_table, construct and apply the 10° cut | Explicit frame plus the same cut |

[Generic campaigns](campaign.py) use one warm-up and 25, 19 and 15
randomized paired rounds at increasing sizes, with 13 for SDSS. Each
round includes two original Astropy calls, the candidate and an algorithm
control. Separate worker processes sample peak RSS. The time limit is
1,800 seconds and the memory limit is 3,072 MiB per worker.
[Observed event timings](observed.py) use an untimed validation pass and
30 rounds per workflow. Each of the six permutations of two reference
arms and one candidate occurs five times. A seeded shuffle fixes order.
Collection between rounds, route checks and validation of every timed
result are outside the clock. The target and angular threshold are
prepared once. There is no independent peak memory sample for this driver.

Each speed ratio divides the median first-reference time by the median
candidate time. A paired bootstrap resamples whole rounds 2,000 times.
Intervals use the 2.5th and 97.5th percentiles. A verdict requires at
least five rounds, reference drift of at most 5%, an effect exceeding
both 5% and twice the A/A drift, and an interval wholly on one side of
1×. This is a stability screen on this host. Confidence intervals do
not account for correlated runs, systematic platform bias or testing
multiple cases. A 100× result would also require a lower bound of
at least 100 and the full science workflow obligations.

## Verification

The final wheel passed 12,168 tests and 389 subtests, with 11 warnings.
All 152 Rust tests passed. The original and alternate imports both passed
the same 51 selected upstream tests. Two runs of the randomized
comparisons, including one installed from the archive into a fresh
directory, produced identical reports. The 418 column tests are part of
the full suite. Additional comparisons and audit controls overlap the
same behaviors and are reported separately.

The [numeric argument](PROOF.md) separates the solver-checked bit
conditions from the assumptions about memory and Python state. The
[earlier evidence](initial/AUDIT.json) and the final audit retain distinct
runtime and source fingerprints. All original data files and all gate
arrays are checked by digest. For the H.E.S.S. observations a separate
minimal FITS reader decodes the headers and records. For SDSS the auditor
slices the three fixed-width fields directly from every row. Cartesian
dot products independently reproduce the angular selections.
