# Coordinate copying in a real spectral analysis and in event cutouts

## Selection

The project-balanced [workload selection](../../workflow-mix.md) includes
Gammapy. Its [public spectral-analysis tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
uses H.E.S.S. Crab observations to fit joint and stacked spectra and
estimate flux points. [The H.E.S.S. Collaboration](https://arxiv.org/abs/1810.04516)
describes this public test release. Keep all four pointings, all source
statements and the original model, binning, maps and fit settings.
The [prior double reference](../../prototypes/gammapy-original150/REPORT.md)
is the independent source of selected-state digests and the evidence
for separating raw volatile fields from the scientific projection.

The [complete diagnostic profile](raw/profile/ranking.txt) includes 80,431
WCS copies, 80,391 with cached coordinate classes. The Python profiler,
WCS inspection and concurrent validation distort durations. An initial
configuration-directory warning is retained. These numbers motivate
this optimization and do not predict production speed. The other large
costs, including Gammapy root finding and model evaluation, remain.

[Cutout2D](https://docs.astropy.org/en/stable/api/astropy.nddata.Cutout2D.html)
is a public Astropy workflow that copies an input WCS for each stamp.
Use this separately designed calculation to vary the copy count.
It contributes no extra project votes. The static [code survey](../development229/SURVEY.md)
counts identifiable call sites in ten packages. It does not establish
copy rates, an astronomer population distribution or independent native
coverage.

## Controls and assignment

One interpreter at a time, CPU 1, fixed hash seed, one numeric-library
thread and a fresh process per role. The installed build, reference code
hashes and lockfiles are retained. A and B are separate stock Astropy
processes without Rastropy imported. C uses the explicit scoped
accelerator on original Astropy imports. D, only for the cutouts, changes
the WCS import to the local subclass and uses no scope. Parsing, math,
array handling, plotting, fits and model evaluations retain the stock
implementations outside eligible operations. The timings include
opening and closing the accelerator scope.

Run separate untimed gate workers first. They capture dispatch and add
checks. A failed gate or an unclassified difference blocks comparisons.
Record timings from new workers only, with dispatch counting off. Stop
on failure. No retries, outlier rejection, control selection or change
of baseline after seeing timings.

### Complete spectral analysis

Run six rounds in order ABC, BCA, CAB, CBA, ACB, BAC. Each is one execution
of each role in that order. Prepare imports by executing source units
1–15 in an independent namespace in each process. Start the actual recipe
in a fresh namespace. Compile the 107 source spans with original line
numbers and compare each digest. Use local public observations and indexes,
offline IERS and the Agg backend. Use a clean per-worker HOME and config.
Execute all original units, including imports, printing, display calls,
all estimators, FITS and YAML reads and writes. Use wall and process
CPU deltas around each unit and around context entry and restoration.
Report their sum and a separate diagnostic for units 71 and 104 combined.
Exclude interpreter startup, dependency preparation, observer work between
statements, post-run PNG rendering and validation. Observers can still
influence later timing or state. Cache temperature and host scheduling
are uncontrolled. This is a prepared offline replay.

Each worker must meet the frozen reference for every selected field and
alias at all 19 checkpoints. Require exact statistics, warnings including
locations, raw standard streams and all eight rendered PNG digests.
Check all saved NPY descriptors against the archived bytes. Verify FITS
checksums, all data plus padded regions and nonvolatile cards in order.
Retain full products. Permit differences only in creation times, generated
object names, time-related checksum comments, validated checksums, and
matching creation records in map metadata. Require identical YAML body
except creation time, with valid body checksum. Never award full byte
or unobserved state equivalence for these comparisons.

### Event-centered cutouts

| Tier | Real event positions | 65 × 65 stamp pixels |
| --- | ---: | ---: |
| Medium | 512 | 2,163,200 |
| Large | 4,096 | 17,305,600 |
| Super | 30,129 | 127,295,025 |

Use a single 4,096-square TAN count image centered at (83.633, 22.0145)
degrees, 0.04 degree pixels, from all events in observation ID order.
Keep even the events far from the center. Use nested prefixes in file
order without repeating positions. Build and populate WCS metadata,
read and project the source catalog, histogram, and take 32 warmup
cutouts before timing. The timed operation requests strict copied
stamps, adds each to a uint32 stack and records original origins and
new WCS reference pixels. The event stack is an engineering exercise
with real directions and counts. It is not a source-significance estimate.
The pixel count includes overlapping stamps, not unique observations.

Run medium, large and super in each of eight rounds, in orders ABDC,
BCAD, CDBA, DACB, DACB, CDBA, BCAD, ABDC. Check per-pixel bytes in the
gate, stamp geometry, ownership and WCS state. Check complete stacked
counts, sums, image, positions, origins, CRPIX and warning records in
every worker. The separate oracle uses extended-precision tangent-plane
arithmetic, nearest-pixel binning and direct image slices. Its final
comparison against WCSLIB measures observed error versus distance to
a rounding boundary. It supplies no uniform error bound for other data.

## Fixed analysis

Use ratios of median elapsed times and percentile 95% intervals from
20,000 paired round resamples, NumPy seed 255. The reference is A.
Label direction only if A/B's median is in [0.95, 1.05], the comparison
interval excludes one and the effect exceeds both 5% and twice the A/B
median deviation from one. The strict speed screen requires the entire
A/B interval in [0.95, 1.05] and the speed interval's lower endpoint at
least 100. Project qualification separately requires the full parity
obligations. The estimates describe variation on this host with few
rounds. They cannot measure population prevalence, guarantee a speedup
or establish uniform equivalence. Peak RSS is the whole worker high
water mark. Only the spectral analysis is a whole project candidate.

