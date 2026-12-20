# Which published binaries survive a blind search of both period bands?

We use “blind” only for the **period search**. All 33 positions are
known binaries. This is a retrospective recovery test. It cannot estimate
survey completeness, contamination, the cost of selecting targets, or
the number of undiscovered objects. No new Astropy methods are required.

[Target list](targets.csv) · [Measurements](epochs.csv) · [Provenance](provenance.json) ·
[Selection code](archive.py) · [Search](../../../examples/keller_population.py) ·
[Scoring rules](scoring.py) · [Earlier full-grid tests](../eclipse_grid/METHOD.md)

## Inputs fixed before the searches

Use [Keller et al. (2022), section 3.1, Table 1 and Tables A3–A4](https://arxiv.org/pdf/2105.14028).
Keep the published coordinates in degrees and period in days.
Use the tables in order, including all rows from each.

| Group | Count | Scientific question |
|---|---:|---|
| Table 1 | 18 | Do the reported periods emerge at these positions? Three exceed the 0.1 d ceiling |
| A3 | 9 | Do previously known systems reappear? Printed precision varies by row |
| A4 | 6 | Can a forced search recover periods of binaries omitted by catalog selection? |

The six A4 systems were absent from the white dwarf input catalog
according to §5.1. Relaxing the subsequent variability cuts alone could
never have included them. This test supplies the positions. Nine stars
also have [higher precision periods in seconds](burdge.csv) in
[Burdge et al. (2020), Table 3](https://arxiv.org/pdf/2009.02567#page=11),
including the six A4 targets. Treat this as an additional reference.
The discovery data can overlap. The periodogram searches never see
either set of labels. We already examined one of the 33 targets
[J1637+4917 with a different time window](../keller-bls/README.md).
Before timing we checked file structure, flags, counts, time spans and
initial photometric cuts. We did not search these 33 prepared curves.

Use a 1 arcsecond cone around each tabulated position, selecting objects
via the [IRSA light curve API](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html).
The collection defaults to the latest public release. IRSA limits
historical collections. These are **current measurements during the
DR3 observing windows**. They can differ from DR3 in calibration, object
association, flags and available detections. No proper motion correction
or independent deblending was attempted.

1. Drop bit 15 with `BAD_CATFLAGS_MASK=32768`. Adopt the program, band
   and date rules in the [DR3 notes, §2](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr03/ztf_release_notes_dr03.pdf#page=2).
   From MJD 58194 inclusive retain program 1 in g and r through 58848
   inclusive and programs 2–3 in g, r and i through 58483 inclusive.
   Sort by HJD and exposure ID. Require a unique exposure per object,
   increasing times, finite measurements, positive errors and an r band.
2. IRSA returned 75,945 rows. We retain 20,879 epochs, including 275
   with nonzero source flags. The [ZTF Science Data System guide,
   §§10.3, 10.6 and p. 104](https://web.ipac.caltech.edu/staff/fmasci/ztf/ztf_pipelines_deliverables.pdf#page=104)
   distinguishes image quality from source warnings. J0219+4623 has
   bit 12, a bright-source halo flag, throughout. Requiring zero would
   discard all its 259 observations. Report the count with no flags
   alongside every result. We chose the uniform image-quality cut after
   inspecting the flags. We do not infer that flagged fluxes are clean.
3. Align each filter median to r, negate the magnitudes and subtract
   the first HJD. Use equal weights. No barycentric conversion, period
   derivative, physical modeling or epoch comparison. Compute the
   following criteria but **search all 33**. Require at least 100
   epochs, population variance at least 1.5 times mean squared
   magnitude error, positive (mean minus median) divided by population
   standard deviation, and at least five epochs more than two such
   standard deviations fainter than the median. These conventions,
   including the interpretation of sigma, are ours. They pass 29 of 33.
4. For each band, run the [same grids](../../../benchmarks/keller_bls.py)
   as the earlier test with the actual observed baseline. Use increasing
   frequency from 1/Pmax with step 0.0005/(Pmax × baseline). Bands
   cover 0.004–0.01 d and 0.01–0.1 d. Durations start at 0.0005 d and
   increase by 0.1 dex up to 0.003 d and 0.008 d, giving 8 and 13
   durations. An exact shared endpoint is evaluated in both searches.
   Evaluate all 428,950,215 trial periods across the 66 grids. Use
   Astropy fast likelihood, oversample 10. Never narrow around a label.
5. Select the **largest raw likelihood across both bands**. Use the
   short band first on an exact tie, and the first index within each.
   Save all equal maxima and hashes of all their masks for audit.
   Require fitted duration ≤ half the period, at least five observations
   inside the mask and distance greater than 0.0005 d from both 0.02 d
   and 0.1 d as post-search criteria. These criteria and the preselection
   are separate from the raw maximum. No visual vetting, refitting,
   alternative weights or manual alias choice.

## Scientific checks

Primary outcome for Table 1 is the first global maximum within **one
frequency step** of the printed period, regardless of cuts. Use the
step for the winning band. Report the number both over all 18 and over
the 15 in range. Preserve misses and selection failures. Count
frequencies at twice and four times the reference separately using
the same one-step tolerance in the searched frequency. Count a
secondary tied maximum only as a diagnostic. A precise period match
alone says nothing about the physical nature of the modulation.

Repeat for A3 and A4. Also report offsets relative to Burdge for
the nine entries with precise published periods. Use those offsets
for the main A4 check. The rounded Keller periods can differ by
many frequency steps even for an otherwise correct peak. HJD,
sampling, evolution of the orbit and errors in the published
ephemerides can all matter. Do not use the alternate reference to
turn a primary miss into a success. Show preselection, postselection
and agreement with labels separately. This allows a count of known
systems retained if the variability cuts are relaxed on this list.

## Cost and parity

One full two-band search per target per configuration in fresh
processes. Two processes use unmodified Astropy and two use the same
release wheel and `accelerate_transit_search(workers=1)`. The input
and the full public call are identical. Use the locked build, Linux
x86-64, Python 3.12.16, NumPy 2.5.5 and Astropy 7.2.4. Pin to one
logical CPU. Distribute targets by zero-based index modulo five across
five runners, with one comparison at a time on each. Use the first
33 rows of [nine balanced four-row blocks](../development275/schedule.py),
seed 2752026, assigned in table order. The last block is incomplete.
The unit here is a target. There is no unscored warm-up or reuse of a
periodogram. The [one-source trial](../eclipse_grid/METHOD.md) tests
repetition separately.

Sum the elapsed and process CPU times for file preparation and cuts,
model and grid creation, both scoped power calls, first peaks, masks
and candidate extraction. Exclude import, download, hash verification,
alternative ties, matching to references, serialization, final two-value
comparison and process launch. Measure peak resident memory across the
worker, including validation. Enforce identical outputs and layouts
on every matched visit, including all seven fitted arrays and the
period grid, objective, exact ties, candidate decisions and transit
masks. Require no input or binding changes, warnings, crashes or
fallbacks. Stop on unexplained disagreement. Preserve completed
records separately and do not replace noisy visits.

Show summed CPU and elapsed seconds across all targets for the first
reference and Rust processes, with both independent repeats. Elapsed
totals are sums on the individual machines. They exclude concurrent
scheduling and are not the duration of the hosted run. Pair the
clocks per target. Compare medians and ratios of sums, bootstrapping
10,000 resamples of complete targets with replacement within each
runner using `default_rng(3832026)` and linear 2.5 and 97.5 percentiles.
Require the intervals of both first-to-repeat ratios of sums to fall
within 0.95–1.05. Require a ratio of sums above 1.05 with a lower
limit over 1 to claim acceleration. Ratios below 0.95 with an upper
limit below 1 indicate slowdowns. Other results are inconclusive.
Use the same rules independently for median ratios. These intervals
reflect case variability on these machines. They cannot establish a
population rate or uniform acceleration.

Replay CPU budgets of **1, 2 and 4 core-hours** on just these recorded
targets. Use a fixed shuffled order, `default_rng(3832026).permutation(33)`,
the same for each method and repeat. Stop before the first source
that would exceed the budget, with no skipping. Cap at 33. Compare
numbers of completed searches and matched periods. Do not scale to
the survey or to a week on different hardware.

## Data credit

This work uses public observations from the Samuel Oschin Telescope
at Palomar Observatory as part of the Zwicky Transient Facility.
See [ZTF acknowledgments](https://irsa.ipac.caltech.edu/Missions/ztf.html)
and the [DR3 release notes](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr03/ztf_release_notes_dr03.pdf).
ZTF was supported by the National Science Foundation under grant
AST-1440341 and by its collaborating institutions. The NASA/IPAC
Infrared Science Archive is operated by Caltech under contract
with NASA. The target coordinates and comparison periods are from
the cited Keller and Burdge tables.
