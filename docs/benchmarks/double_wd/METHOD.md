# Would a wider period range or more observations recover additional binaries?

We will use the **same seven known systems** for both decisions. Extend
the upper period limit from 0.1 to 0.2 days. Independently, extend the
discovery observations from the end of 2019 to the end of 2023.
Compare stock Astropy with its accelerated call under each of the four
settings. Keep the observations from 2024–25 for evaluating the fitted
windows.

## What we know before searching

Use all of [van Roestel et al., Table 1](https://arxiv.org/pdf/2505.15580#page=4),
including the two systems previously searched in our
[Keller sample](../keller_sample/README.md). Five positions are new to
this project. The [periods and epochs](targets.csv) are from
[Table 3](https://arxiv.org/pdf/2505.15580#page=8), using the displayed
central values in days on the BJD TDB scale. Three periods exceed
0.1 days. The other four fit both search ranges. We inspected the
coordinates, dates, counts, flags and timing conventions before
running the searches. We know the labels, and we already know results
from a different selection and timing system for the two overlaps.

These are known eclipsing double white dwarfs identified in ZTF
data. The publication can use some of the same observations. Later
dates are held apart from **our** fits. The targets have multiple
reasons to be easy or difficult to recover. The comparison cannot
estimate survey completeness, the number of new discoveries, or a
false alarm rate. We use [Keller et al., section 3](https://arxiv.org/pdf/2105.14028#page=3)
as a source of grid parameters. The sample, scoring and extension
are our choices. We do not reproduce either paper's full analysis.

## Observations and timing

The [archive program](archive.py) queried the
[IRSA light curve API](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html)
at the coordinates in Table 1. Use the latest public collection at
retrieval, with `BAD_CATFLAGS_MASK=32768`. The [manifest](provenance.json)
records both queries for each system, including the full response
hashes. The [frozen table](observations.csv.xz) preserves the fields
needed to verify selection and time conversion. Live queries may change.

We first used one arcsecond, as in the Keller study. J0238+0933 had
only g-band measurements. Its individual positions suggested that the
rounded table coordinates could exclude associated objects. We
expanded **all seven** cones to two arcseconds. Only J0238+0933 changed,
from 439 to 1,532 observations. Its eight object identifiers have
median positions within 0.10 arcseconds of one another. Require one
measurement per exposure, all earlier records unchanged, and pairwise
separation below 0.25 arcseconds for the median positions of each
system's objects. These checks support the association. They cannot
exclude blending or misidentification.

Use all 15,144 detections in g, r and i, including programs 1–3 and
91 measurements with other source flags. Count the warnings. Keep
the same rules throughout. The filters and programs in these dates
differ from the historical DR3 observation limits. Missing detections,
especially near eclipse, can affect recovery. Treat individual exposures
as instantaneous observations at their midpoints. Report exposure
lengths because a long exposure can dilute a short eclipse.

| System | Through 2019 | Through 2023 | Later | In Keller sample |
|---|---:|---:|---:|---|
| J0221+1710 | 478 | 1,027 | 153 | No |
| J0238+0933 | 604 | 1,324 | 208 | No |
| J0720+6439 | 569 | 1,496 | 174 | No |
| J1110+7445 | 665 | 2,090 | 347 | No |
| J1356+5705 | 1,607 | 4,426 | 288 | Yes |
| J1758+7642 | 811 | 1,966 | 343 | Yes |
| J2249+0117 | 358 | 1,086 | 216 | No |
| Total | 5,092 | 13,415 | 1,729 | |

Use the recorded MJD in [58194, 58849), [58194, 60310) or [60310, 61041)
respectively. Treat the MJD as UTC at exposure start and add half
the exposure in seconds. The [DR17 notes, item 15](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr17/ztf_release_notes_dr17.pdf#page=12)
and [IRSA time series guide](https://irsa.ipac.caltech.edu/onlinehelp/irsaviewer/irsaviewer/overviewTSV.html)
distinguish the MJD from the midpoint HJD. Earlier documentation can
differ. Independently verify each midpoint by recomputing HJD.
The largest discrepancy in this snapshot is 0.005691 s. Reject a
replay at or above 0.05 s.

Use [Astropy time and light travel corrections](https://docs.astropy.org/en/stable/time/index.html#barycentric-and-heliocentric-light-travel-time-corrections)
with the built-in ephemeris, bundled Earth orientation data, fixed
ICRS position, and the [Palomar site in Astropy's registry](https://github.com/astropy/astropy-data/blob/gh-pages/coordinates/sites.json).
The Hale position approximates the nearby Samuel Oschin Telescope.
Convert the midpoint to TDB and add the barycentric correction. Store
days relative to 2,450,000 after subtracting that integer from the
first part of the two-part date. Check the conversion within 1 ms on
replay. This check measures numerical reproducibility. Actual timing
also depends on the exposure metadata, shutter, position, proper motion,
period evolution and ephemeris. Neither bound certifies the physical
epoch to millisecond accuracy.

## Search definition

Select the dates first. Within each window align each filter median
to the r median, negate the magnitudes, subtract the first discovery
time and use equal weights. Never use held-out magnitudes to align
discovery photometry. Force a search independent of the variability
cuts. Use the same [Astropy BoxLeastSquares](https://docs.astropy.org/en/stable/timeseries/bls.html)
with `method="fast"`, `objective="snr"` and `oversample=10` in both
programs. We chose depth SNR after the [previous score comparison](../bls_objective/README.md).
This choice favors an objective already tested on two of these stars.
Use all allowed durations with no additional width or alias cut.

| Range | Periods in days | Duration ceiling | Trial periods through 2019 | Trial periods through 2023 |
|---|---|---:|---:|---:|
| Short | 0.004–0.01 | 0.003 d | 12,670,358 | 43,263,489 |
| Long | 0.01–0.1 | 0.008 d | 76,022,126 | 259,580,906 |
| Extension | 0.1–0.2 | 0.008 d | 8,446,906 | 28,842,325 |

In a band [L,H] with observed span T days, start at frequency 1/H.
Use increments of 0.0005/(H T) through index floor((H/L−1) T/0.0005),
with the division by 0.0005 before multiplication by T in the code.
Clip the last frequency to 1/L if needed and invert. Retain coincident
endpoints in both ranges. Durations start at 0.0005 d and advance by
0.1 dex through the ceiling. Evaluate in the listed band order with
increasing frequency inside each band. Use the same bounded batches
in both programs. Neither fitter reads the published period or epoch.
The two-range answer is the best over the first two bands. Reuse this
work and add the third band to obtain the extended answer. Both
answers can be computed from one stream because the objective for a
given trial period is independent of all other trial periods.

## Recovery and forecasts

The primary outcome is the number of **first maxima** within one
frequency step of the published period, out of seven at each setting.
Use a fixed tolerance for each star from the **through-2019** baseline
and the band containing its label. Require the published period to
lie in the searched range. Keep out-of-range systems in the denominator.
Report the five new positions separately. List results for every star.
Keep the earliest maximum on an exact tie. Also report any exact
maximum in tolerance, and the stricter count using the actual step
of each search. Do not substitute either for the primary result.
Check first peaks at half or twice the published period separately
using the same rule at that harmonic. A half-period peak can be
consistent with two eclipses per orbit. It gets no direct-match credit.

For the 28 fixed predictions, compute the signed offset in seconds
from the published reference eclipse nearest BJD 2460676.0 to the
nearest fitted center. Use constant periods in both ephemerides,
with no cycle correction based on later data. Positive means the
prediction is late. Report whether the reference center falls strictly
inside the fitted box. This compares two predicted epochs. Detection
in later photometry is a separate question.

Compare with the 1,729 later observations, aligning the filter medians
within the later window. Use the [same rank contrast and phase
diagnostic](../score_forecast/METHOD.md#phase-diagnostic) with the
actual fitted epoch, period and duration. For each inside–outside
pair score +1 for fainter inside, −1 for brighter inside and zero on
a tie. Report the mean over all pairs if each side has at least five
measurements and the duration is strictly between zero and one period.
Otherwise report insufficient coverage. Independently verify the
pair sum using centered ranks. Use the inclusive rotation threshold
0.05/28 = 1/560 for all forecasts. Report when a pass would be
[impossible even for ideal fluxes](../PHASE.md). The rotation
assumption can fail with time-dependent selection or aliases.
These exploratory comparisons use correlated predictions. The earlier
experiments on overlapping sources are outside this family of 28.

## Data credit

This work uses observations from the Samuel Oschin Telescope at
Palomar Observatory as part of the [Zwicky Transient Facility](https://irsa.ipac.caltech.edu/Missions/ztf.html).
ZTF was supported by the National Science Foundation under grants
AST-1440341 and AST-2034437 and by its collaborating institutions.
The NASA/IPAC Infrared Science Archive is operated by Caltech under
contract with NASA. Consult the [release notes and acknowledgments](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr13/src/dr13.html)
when reusing the public measurements. Coordinates and comparison
ephemerides come from the two van Roestel et al. tables linked above.
