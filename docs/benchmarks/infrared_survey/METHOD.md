# Can a two-band search locate published infrared flares?

## Primary questions

1. Among all **823 published flare hosts**, how often does a simple
   search locate the catalog peak to within 90 days? Does using
   Rastropy change any boundary, decision or output byte?
2. Does a **complete local job**, including reading individual
   exposures, selecting, stacking and matching visits, fitting both
   bands and writing the candidates, get faster when the only code
   change is to select Rastropy's Bayesian Blocks function?

This is a prospective plan on archival data. We fixed it after checking
the catalog layout and exposure queries and before fitting or scoring
the sample. We retain missing and disputed identifications in the
denominator. This is a positive sample selected using related data
and a related method. It cannot estimate survey completeness, purity,
a background rate or an intrinsic flare fraction.

## Published inputs and scope

[Necker et al. (2025), sections 2.2–2.3](https://arxiv.org/pdf/2407.01039#page=3)
used WISE visits, Astropy Bayesian Blocks and several additional cuts.
Use the 30 June 2026 version of [VizieR J/A+A/695/A228](https://doi.org/10.26093/cds/vizier.36950228).
The [correction](https://www.aanda.org/articles/aa/pdf/2026/08/aa61646e-26.pdf)
affects physical quantities. We do not fit luminosities, temperatures
or radii. We use the public position, parent ID, name, W1 and W2
excess limits, number of detections and observer-frame mean peak time.

The [downloader](archive.py) submits public positions to
[IRSA Gator](https://irsa.ipac.caltech.edu/docs/howto/gator_prog_interface.html)
in sequential batches. Use two-arcsecond cones for both
[AllWISE multi-epoch photometry](https://irsa.ipac.caltech.edu/data/WISE/docs/release/AllWISE/expsup/sec3_1a.html)
and [NEOWISE single-exposure detections](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html).
Retain both bands and flags. Keep a complete, validated pilot query of
64 NEOWISE positions. A second query of that size failed validation.
Split all subsequent NEOWISE queries into at most 16 positions. A
missing or partial response must stop extraction. A complete response
can have zero detections for an individual position.

[Normalize](normalize.py) only the selected columns. Keep numeric
magnitudes and errors to 0.001 mag, time to 10⁻⁸ days and distance
to 10⁻⁶ arcsec. Keep the AllWISE source key as an integer. Hash the
selected columns of each batch and the decoded full table independently
of changing server headers. Retain all dates in the frozen data.
Build a local, uncompressed binary FITS table from this file and a
separate ordered list of parent IDs before running the application.
No labels are in either input.

This is an independent detector. Our aperture, association, flags,
use of simultaneous valid measurements, stacking, excess statistic,
choice of peak and final cuts differ from those of the paper.
In particular, we do not run the original source clustering, timewise
photometric calibration, Ampel units, visual vetting or astrophysical
classification. Agreement with a date alone cannot confirm the nature
of a transient.

## From exposures to visits

* Use times strictly before MJD 59945 (1 January 2023 UTC). For each
  parent ID select the AllWISE source of smallest reported separation
  before applying quality cuts. Prefer the smallest source key on
  a tie. For each remaining parent and time keep just one row, nearest
  first, then smallest source key, then first in normalized file order.
  Do not replace a poor observation with a better-looking neighbor.
* Demand clean contamination flags in both bands (`00`), finite
  profile-fit magnitudes and finite positive magnitude errors at most
  0.2 in **both** bands. For NEOWISE also require `A` or `B` in each
  band, positive `qual_frame` and positive `qi_fact`. The AllWISE table
  uses the epoch columns and has no such extra test here.
* Group the retained rows by parent ID and time. A gap strictly
  exceeding 60 days begins a new visit. Require at least three
  retained exposures. Use their median MJD. This gives W1 and W2
  exactly the same visit times. Adjacent visits may be years apart.
* For band magnitude `m` and reported error `e`, set relative flux
  `f = 10**(-0.4*(m-12))` and propagated error
  `s = 0.4*ln(10)*f*e`. Set the visit flux to the median. For `k`
  exposures use the larger of `sqrt(sum(s²))/k` and
  `1.4826*median(abs(f-median(f)))/sqrt(k)`. This uncertainty is a
  heuristic scale for the median. Systematics can be correlated.

## Detection with no catalog labels

Fit every parent with at least two visits, once per band. Keep all
other parents as nondetections. Use `fitness="measures"` and the
[point-measure prior](../../../examples/neowise_blocks.py)
`1.32 + 0.577*log10(n_visits)` from equation 3. Keep time, flux
and error in increasing-time order. Preserve all raw returned arrays.

1. Within a band, summarize each fitted block by the arithmetic mean
   of its visit fluxes. Initialize a baseline with the lowest mean,
   breaking ties by first index. Test the remaining blocks in order of
   increasing mean. After each addition recompute the baseline from
   all its visits. Let `u(S) = sqrt(sum(s_i²))/len(S)` for visit
   errors in set `S`. The comparison scale is the larger of the
   population standard deviation of the baseline flux and
   `hypot(u(baseline), u(next))`. Merge when the next mean exceeds
   baseline by **at most** five times this scale. Stop at the first
   failure. All remaining blocks are excesses.
2. Require at least two consecutive visit indices with excess in
   **both** bands. For each such maximal run find the largest flux
   in each band, first in a tie. Score each peak by subtracting its
   baseline and dividing by the maximum of baseline scatter and
   `hypot(u(baseline), s_peak)`. Choose the run with the largest
   sum of these scores, first on a tie. Report the average of the
   two peak dates and the first and last dates of the joint run.
3. Separately compute each band's sum of squared standardized
   deviations from the median visit flux, divided by `n_visits - 1`.
   Count how many fits, candidates and matches a preliminary cut
   strictly above one in **both** bands would have excluded. The
   primary analysis does **not** apply this cut.

The job writes one deterministic CSV row per parent including the
visit count, preliminary-cut decision, chosen interval and peak. The
analysis reads the labels only after prediction. A primary match has
absolute date error **≤90 days** against `RefTime`. A secondary
overlap requires a nonempty intersection of the predicted closed
interval with **each** published band interval separately. Report
the number with both outcomes. Show signed offsets, missing cases
and recovery stratified by retained visits (0–1, 2–8, 9–15, ≥16).
Do not choose a new tolerance or detector based on this comparison.

## Timing controls and checks

Compare stock Astropy with both the direct Rastropy function and the
original Astropy import under `accelerate_bayesian_blocks()`. Use
six independent interpreters, two per method, on one logical CPU.
Time methods serially. Exclude one fixed warm-up per process and
run 36 matched rounds on the same data. Each successive six rounds
uses a freshly randomized six-treatment design balanced by position
and within-round ordered neighbors. Use Python `random.Random(3892026)`.
Keep the first process of each pair for totals and the second to test
repeatability. Require the release wheel, environment, measured files,
runtime versions and CPU affinity to match before recording results.

The primary performance endpoint is **elapsed time from opening local
FITS to closing the CSV, Astropy divided by direct Rastropy**. Include
the cost of entering and leaving the acceleration scope in that variant.
Use a warm file cache with no forced disk flush. Record CPU time,
elapsed time and the nested fit clocks separately. Report peak RSS per
process including validation. Exclude interpreter startup, download,
initial CSV-to-FITS conversion, imports, output comparison, label
matching and permutations. Retain all samples. Compare medians of
paired within-round ratios, using 10,000 whole-round bootstrap
resamples with NumPy seed 3892026 and linear 2.5th and 97.5th
percentiles. Apply [the same rules](../record_checks.py) per
comparison and clock. Withhold a factor unless both repeat intervals
are contained in [0.95, 1.05]. Faster requires median >1.05 and
lower limit >1. Slower requires median <0.95 and upper limit <1.
A 100× claim requires a lower limit of at least 100. Treat all secondary
comparisons as exploratory without multiplicity correction.

Require matching inputs, quality and assignment masks, prepared arrays,
all block edges, selected runs and CSV bytes. Check for unexpected
warnings, input mutation, fallback, layout or binding changes, missing
rounds and failed calls. These are empirical checks on a fixed corpus.
The [short-series analysis](../variability/PROOF.md) and
[dispatch obligations](../sparse_dispatch/METHOD.md#what-must-stay-equivalent)
state the conditions for the solver. They cannot prove that the
photometric model, labels, uncertainty formula or selection rules are
correct for other surveys.

## Shuffled dates

As a control, use 100 independent joint permutations for every source
with at least two visits. Use NumPy PCG64 seeded via
`SeedSequence([3892026, parent_id, replicate])` for replicates
1 through 100. Keep dates fixed and move paired fluxes and errors
together in both bands. Repeat both Astropy and direct Rastropy
fits. Check all partitions and decisions before scoring. Report the
observed and shuffled numbers of candidates, date matches and overlaps,
including the median and central 95% empirical range of the shuffled
counts. This comparison breaks temporal structure while retaining
the observed brightness distribution and correlations between bands.
A shuffled flare host is not a negative label. Do not interpret a
permutation match fraction as a false alarm probability for quiet stars.

## Data credit

The analysis uses the corrected catalog of Necker et al., A&A **695**,
A228, obtained through CDS VizieR, Strasbourg. The
[NASA/IPAC Infrared Science Archive](https://irsa.ipac.caltech.edu/ack.html)
is operated by Caltech under contract with NASA. The
[WISE and NEOWISE programs](https://irsa.ipac.caltech.edu/data/WISE/docs/release/AllWISE/expsup/sec1_6b.html)
supplied the exposure data. WISE is a collaboration of UCLA and
JPL/Caltech. NEOWISE is a collaboration of JPL/Caltech and the
University of Arizona. NASA funded both missions. The data retain
their source attribution separately from the software.
