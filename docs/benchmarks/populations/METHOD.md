# From light curves to detections

How much does the signal affect the cost of Bayesian Blocks? Does
using a faster solver change which cataloged flares we recover? Compare
a real search, shorter file-to-table analyses and controlled noise
realizations. These are deliberately different questions.

[Application examples](../../../examples/stellar_blocks.py) ·
[Flare detector](../../../examples/flare_recovery.py) · [Data acquisition](archive.py) ·
[Short-series parity](../variability/PROOF.md) · [Solver argument](../development293/PROOF.md)

## Primary scientific check on GJ 1243

Use the [Davenport et al. (2014) paper](https://arxiv.org/abs/1411.3723)
and the authors' [public flare catalog and photometry](https://github.com/jradavenport/GJ1243-Flares/tree/1732d4130daf663532596749d566d8f78be8f7b2).
The following rules are fixed before computing the two recovery
scores. We inspected the format, sampling, ranges, gaps and validity
of indices. These data are public, and this is a retrospective
comparison on one star. The paper did not use this block detector.

1. Read all 434,164 short-cadence samples of time, raw flux and error.
   Exclude the supplied detrended series. Split at gaps longer than
   30 minutes, retaining all 123 segments including the three-sample
   ones. Process each independently. Subtract a 121-sample running
   median with reflection at boundaries. For shorter segments use the
   largest odd width that fits. Divide the residual by each reported
   standard error. These standardized residuals can still be correlated.
2. **Block detector.** Call `bayesian_blocks` with Gaussian point
   fitness, unit errors and `p0=0.05` once per segment. Mark samples
   in intervals with mean standardized brightness greater than 2.5.
   **Threshold detector.** Skip segmentation and mark individual
   samples greater than 2.5. The latter is a simple comparison with a
   different output, inspired by the paper's consecutive-sample cut.
   It uses the same preprocessing as the block detector.
3. Both require at least two consecutive marked samples. Merge retained
   runs separated by a single unmarked sample. Never merge across
   segments. Save half-open integer sample ranges. Only after detection
   open the catalog. No times, interval endpoints, flags or confidence
   votes from that file enter either detector.
4. Compare all 6,107 published ranges. Convert the inclusive stop
   index to an exclusive bound. Check that both endpoints reproduce
   the given times exactly. Ten peak times lie outside their own
   intervals. Use start and stop only, retaining those ten.
5. Primary recovery requires **two or more common samples** in one
   prediction and one label. Match one to one in order to prevent
   fragmented events from earning multiple hits. Also report the
   stricter rule requiring intersection over union ≥ 0.5 as well.
   A broad candidate can pass the first and fail the second.
6. Both lists have ordered disjoint intervals. If a pair fails,
   the earlier-ending interval cannot overlap any later interval of
   the other list, so advance that one. If a pair passes, an optimal
   solution can always include it. Distinct matches crossing one
   another are impossible. Replacing the first conflicting match
   therefore loses at most one and gains one. Induction gives maximum
   match count. The assignment within a tie follows the earlier pair.
7. Report the fraction matched for all labels, for 4 or more human
   identifications versus fewer, for durations at least 20 minutes
   versus shorter and for complex versus classical labels. Also report
   the fraction of predictions matched. **An unmatched prediction is
   not an established false positive.** The catalog is incomplete and
   its selection also used this photometry. To check incidental overlap,
   rotate candidate indices by half the sample count and drop a range
   crossing the seam. This ignores calendar gaps and is only a diagnostic.
   The [simulation study](../variability/METHOD.md) supplies labeled nulls.

Use the paired timings to compare the **same detector** with Astropy
and with Rastropy. The threshold baseline has its own clock. It has
no block boundaries and cannot demonstrate a speedup of Bayesian Blocks.

## Observations with different signals

| Case | Input | Selection and limits |
|---|---|---|
| low | Kepler-69, KIC 8692861 | 4,067 retained points. Low relative scatter in this quarter. A known planetary system, without an assumption of constant brightness |
| flare | [GJ 1243, KIC 9726699](https://arxiv.org/abs/1411.3723) | 3,670 long-cadence points. Distinct from the short-cadence recovery test |
| binary | [KIC 9832227](https://keplerebs.villanova.edu/overview/?k=9832227) | 4,176 points, eclipsing binary. Segmentation alone cannot estimate the orbital period |
| agn | [KIC 9650712](https://ntrs.nasa.gov/api/citations/20210011469/downloads/Boyd_Complex%20variability%20of%20Kepler%20AGN%20revealed.pdf#page=4) | 4,084 points, active galaxy. Pipeline detrending can affect slow variability |
| xray | [Chandra 47 Tuc](https://cxc.harvard.edu/ciao/threads/lightcurve/), ObsID 953 | Two source apertures with 2,432 and 1,950 events, including repeated frame times |
| wise | [NEOWISE exposures](../variability/METHOD.md#observing-template) | Both bands, 277 accepted exposures in 22 visits each |

The four Kepler files are long-cadence quarter 10 products from
[NASA's MAST archive](https://archive.stsci.edu/missions-and-data/kepler).
Each contains 4,573 rows. Apply the same [cuts and conversion](../../../examples/kepler_blocks.py)
to all four. Keep finite time, corrected flux and positive finite
uncertainty with `SAP_QUALITY == 0`. Use fractional deviations from the
median in parts per million, scaling the reported errors likewise.
Fit Gaussian measures with `p0=0.05`. The exercise compares workloads,
without inferring the physical origin of each block.

Read the gzip ACIS-I level 2 event list from the
[Chandra Data Archive](https://cxc.harvard.edu/cda/) via
[HEASARC](https://heasarc.gsfc.nasa.gov/FTP/chandra/data/byobsid/3/953/primary/).
Follow the two source circles of radius 8 sky pixels in the CIAO
tutorial, centered on (4011, 4026.1) and (4034.9, 4023.6). Require
CCD 3 and its single good time interval, including the start and
excluding the end. Keep repeated timestamps. The event fitter sees
2,340 and 1,902 distinct timestamps. Use event fitness, `p0=0.05`,
without background subtraction, exposure correction or an energy
cut. These are algorithm checks, not new X-ray source classifications.

NEOWISE uses the same W1 and W2 exposure preparation and point-measure
prior as the [short visit example](../../../examples/neowise_blocks.py).
Inputs are acknowledged in that [study](../variability/METHOD.md).
NASA's Science Mission Directorate funded Kepler. STScI operates MAST.
This work uses Chandra Data Archive observations and the published
Davenport et al. GJ 1243 data products.

## Controlled comparison of pruning

Use 10 Gaussian noise draws on the same regular 5,000-sample grid.
Use NumPy `default_rng(3822026 + i)` for i from 0 to 9. Standard
deviation is 1. Repeat exactly those noise realizations with the
following known mean signals. Fit `fitness="measures", p0=0.05`.

* **Noise** has constant zero mean. Report the number of curves
  with any internal edge.
* **Excursion** adds 8 to samples [2400, 2600). Expect two internal
  boundaries.
* **Frequent** alternates between 0 and 8 every 50 samples, starting
  at 0. Expect 99 internal boundaries.

Count exact detections at the expected midpoints. Report missed
and extra edges separately. Reconstruct the fraction of candidate
scores visited by the Gaussian solver outside the clocks, verifying
every predicted edge. This measures algorithmic work, independently
of Rust elapsed time. Use the same calculation on the four long-cadence
curves to relate costs to signal structure. The first local exploration
inspected edge counts for the short examples. It did not time them
or inspect the primary flare recovery scores.

## Timed region and verification

For observed inputs start at the local files. Include opening,
preparation, segmentation or threshold detection, candidate selection
where applicable, and writing a new ECSV file. Include synthetic data
generation in the controlled comparison. Use warm files, close without
fsync and exclude deletion. Log a second clock around the calls to the
fitter. This includes Python iteration, prior selection and optional
dispatch counter increments. The threshold method has no inner clock.
Run a separate untimed state check with freshly prepared inputs.

Each case runs on a single pinned logical CPU with numeric libraries
set to one thread. Use the uv lock, CPython 3.12.16, Astropy 7.2.4,
NumPy 2.5.5, SciPy 1.18.1 and the release build. Two processes each
run unmodified Astropy and the direct Rastropy function. GJ 1243
adds two threshold processes. Only the accelerated processes import
Rastropy. Use one full unscored warm-up per process, followed by 12
matched rounds for GJ 1243 and the controlled signals, 24 for the other
inputs. Balance worker positions and adjacent pairs in each block.
No measurement failures are silently discarded or replaced.

Require the prepared inputs, fitted boundaries, output types and layouts,
detections, saved files and scores to agree across workers doing the
same computation. Reject unexpected routes, warnings, input mutations
or binding changes. Differences between detectors are intentional.
Record wall and process CPU time and process peak RSS including checks.
Hash the archive inputs, source files, wheel, extension and reference
modules. No contact with external archives during timed visits.

Report median times and paired speedups, including negative or
inconclusive cases. Resample complete rounds 10,000 times using
`default_rng(3822026)` with linear 2.5 and 97.5 percentiles. Require
both method/repeat ratio intervals on the relevant clock inside
[0.95, 1.05]. Withhold unstable comparisons. A speedup requires
a median above 1.05 with lower limit above 1. A slowdown requires a
median below 0.95 with upper limit below 1. Otherwise the comparison
is inconclusive. Require a lower limit of 100 to count a 100× gain.
These intervals assess repeatability within one run. No cross-host or
survey-wide extrapolation follows. The ten-project count is unchanged.
