# Which eclipses would the variability cuts hide?

## Decision to test

Spend CPU time on every adequately sampled candidate, or first drop
those that fail a variability screen. Count how many **injected**
eclipses the extra searches retrieve. Check what happens to the
number of false leads and whether a predicted dip recurs in later
data. This is a prospective analysis plan for a computational experiment
on archival measurements. The targets need follow-up, and this sample
cannot estimate the intrinsic binary fraction.

Follow [Keller et al. (2022), sections 2–3](https://arxiv.org/pdf/2105.14028#page=2).
Use the same parent catalog, nominal aperture, frequency step, duration
grids and photometric thresholds as far as specified below. They found
232,956 candidates with at least 100 ZTF epochs and selected 16,916 for
box least squares (BLS). Exact source matching, archival photometry,
interpretation of cuts and validation here differ from the paper.
The [known binaries](../keller_sample/METHOD.md) answer a separate
question. Keep those results separate from these new positions.

## Freeze a sample without period or brightness tests

1. Use the entire [corrected Gaia DR2 candidate table](https://doi.org/10.26093/cds/vizier.74824570)
   from [Gentile Fusillo et al. (2019)](https://doi.org/10.1093/mnras/sty3016).
   The [selection code](sample.py) requests seven fields for all 486,641
   rows. Strip field padding, sort by integer Source and hash tab-separated
   fields with LF row endings. Expected SHA-256 is
   `0ad4fc44d9f6881265d55ebe3c398c8bdc97b689b7e0eb367d79c89549ba3d6e`.
   Use all 317,155 rows with declination above −30°. Impose no cut on
   the white dwarf probability. This includes contaminants.
2. Order the rows by SHA-256 of ASCII `rastropy-selection-3842026:`
   followed by the decimal Gaia DR2 source ID. Exclude positions within
   five arcseconds of a previously studied [known binary](../keller_sample/targets.csv).
   Take the **first 64** usable matches. Keep the order and the reason
   for each exclusion. No selection on magnitude, scatter, eclipse
   coverage, best period or availability of later data. The sample size
   limits cost and precision. A single source changes a depth-specific
   rate by 1.56 percentage points.
3. Query the [IRSA light curve service](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html)
   with the unpropagated Gaia J2015.5 position, a one-arcsecond cone
   and `BAD_CATFLAGS_MASK=32768`. Use [the same date, program and filter
   rules](../keller_sample/METHOD.md#inputs-fixed-before-the-searches)
   as for the known systems. These are **current** detections during
   the [DR3 observing dates](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr03/ztf_release_notes_dr03.pdf#page=2).
   No forced photometry, proper motion correction or unique counterpart
   guarantee. A positional match can miss fast-moving stars or include
   neighbors. Keep lower flag bits and report them.
4. Sort discovery rows by HJD, then exposure ID. Require at least
   100 observations, r-band coverage, unique exposures, strictly
   increasing times, finite photometry, uncertainties, limiting
   magnitudes and exposure metadata, positive errors and exposure
   times. Archive failures are errors and cannot be treated as zero
   detections. The record includes unsuccessful positions.
5. Reserve observations between MJD 58849 inclusive and 60310 exclusive
   (2020–2023), g, r and i, programs 1–3, with the same flags. Keep
   these in a separate file. Never use these measurements to fit the
   grid, choose the source, adjust the period or tune the cuts. Require
   the same validity checks for the later curve except for a ten-epoch
   minimum. Missing validation is recorded as a failure to confirm.

## Five comparisons and a sensitivity test per object

Keep measurements and errors associated with their filters. Fix
all random choices using NumPy PCG64 with the [published seeds](signals.py).
One design per source pairs all three depths and the sensitivity test.
Use the permutation of 0 through 63 modulo four from seed sequence
`[3842026, 0]`. In order the groups are short 54 s, short 108 s,
long 54 s and long 108 s. Draw the period and phase from two uniform
variates at `[3842026, 1, index]`. Independently permute the filter
subsets in sorted band order with `[3842026, 2, index, window]`.
Indices start at zero. The discovery window is zero and validation is one.

- **Observed.** Original measurements without a signal added. The
  ground truth is unknown. A candidate is a lead for follow-up.
- **Shuffled.** Permute magnitude and uncertainty pairs together
  within filter, separately in each time window, keeping the actual
  sampling. This removes coherent phase on average while preserving
  the marginal distribution and variability screen. Time correlations
  and weather-dependent effects can be lost. This is a negative control.
- **Injections at 2, 4 and 8 times the median discovery uncertainty.**
  Add a periodic rectangular drop in flux to the original measurements,
  retaining intrinsic variations and noise. Express the depth in
  magnitudes with the same contrast in each band. Randomly balance
  the four combinations of short/long band and 54/108 second duration
  across 64 candidates. Draw the period uniformly in **days** within
  the assigned band, with an independent uniform phase. Include
  periods near vetoes and aliases. Use idealized box shapes without
  an inclination model. Never redraw an injection.
- Average the fractional flux loss over the actual integration time
  centered on [mid-exposure HJD](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr06/src/dr06.html).
  For a full-depth drop of `d` mag covering fraction `q` of an exposure,
  add `−2.5 log10(1 − q (1 − 10^(−0.4 d)))` mag. Use the first
  discovery HJD as the common time origin for both windows. Apply
  the **same ephemeris and magnitude depth** to the later curve.
  Keep the reported errors. These are conditional injections on measured
  epochs, without a model of the noise increase at lower signal.
- **Limiting-magnitude sensitivity.** Repeat the 4× injection dropping
  every eclipse-affected measurement whose dimmed magnitude exceeds its
  reported `limitmag`. Keep untouched measurements. Recompute the filter
  medians, sampling, cuts and grids. A discovery curve falling below
  100 retained observations or losing all r measurements fails both
  strategies. Apply the same rule in validation with its ten-epoch
  minimum. This illustrative hard cutoff cannot predict the actual
  detection probability. Report how many measurements and recoveries
  change. Do not pool this comparison with the primary injections.

## Search and primary outcome

Align the filter medians to r separately for each prepared series. Use
the [same two complete searches and cut definitions](../../../examples/keller_population.py)
as for the known binaries. First record the three variability gates in
sequence. Require population variance divided by mean squared magnitude
error ≥ 1.5, positive mean minus median magnitude and at least five
epochs fainter than the median by more than two population standard
deviations. **Search every eligible curve**, including those that fail
all three. The search itself sees only relative times and negated
aligned magnitudes, with equal weights.

Use the full grids spanning 0.004–0.01 and 0.01–0.1 days and the
8 and 13 widths specified in the [grid protocol](../eclipse_grid/METHOD.md).
Frequency spacing is `0.0005 / (maximum period × observed time span)`.
No zoom or subgrid near the injected period. Select the largest raw
likelihood, short band first and smallest index in increasing frequency
on ties. Preserve all equal maxima and masks. Reject fitted durations
longer than half a period, fewer than five in-window measurements and
periods within 0.0005 days of 0.02 or 0.1 days.

**Primary outcome** at each depth is the count out of 64 for which
the first maximum is within one winning-band frequency step of the
injected frequency **and** passes the post-search cuts. Compare with
the subset that also passes all three prior variability gates on
that injected light curve. Report the paired gain, count of extra
searches and incremental CPU time. Keep the raw one-step result,
ties, half/double periods and phase validation separate. Do not count
harmonics, favorable ties, or later data as rescues. Group by band,
duration and exposure coverage. Report the three depths separately.
Do not count 192 distinct stars. No change to the original project
denominator.

## Fixed phase in later observations

For every winning solution, carry its duration, center and period
forward in HJD. Keep the original epoch. Do not refit the later
photometry. Apply the same simulation if relevant. Test for a **dip**
in brightness at that phase using ranks of the aligned magnitudes
in the later window. Larger magnitudes are fainter.

For N points, use doubled midranks minus N+1, so the ranks sum to zero.
For m points inside the open transit window, the statistic is the sum
of their centered ranks divided by `sqrt(m × (N−m))`. Require at least
five points inside, five outside and a positive sum. Otherwise mark
the prediction unconfirmed. For all eligible masks, consider a common
rotation of all observed phases by a uniform fraction of a cycle.
Compute the length of the phase set with a statistic at least as high
as the predicted one. Integrate all intervals between entry and exit
phases. Include equal scores. Assign zero evidence to phases with
fewer than five points on either side. The [phase test](phases.py)
uses exact integer rank products and dyadic intervals after computing
phase residues in binary64. It does not remove error in the input phases.

Flag support if the upper-tail fraction is at most 0.05/64, with
64 opportunities per scenario including missing validations.
For injections require direct recovery and the post-search checks
before counting a repeated detection. For the real and shuffled
curves count post-search candidates and the subset with phase support.
An unaltered light curve cannot provide its own negative label.
The rotation diagnostic assumes the unknown phase origin is uniform
conditional on the later series and fitted width and period. Shared
seasonal or instrumental aliases can violate that assumption. This
threshold does not correct across scenarios. Long gaps and the limited
grid resolution can smear real eclipses. Record any leads without
claiming discoveries or population rates.

## Parity, feasibility and uncertainty

Run both complete grids with Astropy and one Rust worker on each
eligible curve. Use independent fresh processes, one logical CPU,
one thread and a locked release wheel. Alternate implementation order
within each group of four sources so each starts half the searches
per scenario. Preserve both clocks, process peaks and hashes for
all visits. Require the input state and output layout, all bytes of
the period and seven fit arrays by SHA-256, every maximum, winning
mask, scores and selection decisions to agree. Reject failed or
fallback calls and any warning or changed binding. Keep every
completed record. The later data are evaluated by the analysis only.

The costs include model and grid creation, scope entry, search,
winning mask and scope exit, excluding I/O, signal generation, analysis
and validation. Show both CPU and elapsed totals with initial gates
and without them. Account for the extra searches using the measured
times of the affected sources. The two strategies share exactly the
same results where both retain a source. These are single visits per
implementation for a fixed workload. Do not draw stable speedup
conclusions. The [repeated timings](../eclipse_grid/README.md) address
that question separately.

For the incremental recovery fraction, resample source indices
jointly over scenarios within each of the four band-duration groups,
16 draws with replacement in each group. Use 10,000 bootstrap samples,
NumPy `default_rng(3842026)`, and linear percentile endpoints at
2.5 and 97.5. These descriptive intervals condition on the measurement
model and sampled sources. Unobserved outcomes cannot enter a bootstrap
interval, particularly at a boundary. Do not extrapolate to the survey.

## Replay the selection

From the repository root after [installation](../../../README.md#install-with-uv),
use a new local directory. The first step downloads the Gaia table and
makes one sequential request per candidate until 64 pass. A repeat can
reuse the same cache. Changes in either archive can change the sample.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.eclipse_selection.sample "$out/cache" "$out/inputs"
uv run --locked --no-sync pytest -q tests/test_eclipse_selection.py
```

## Data credit

This work uses the published Gaia DR2 white dwarf candidate catalog
of Gentile Fusillo et al. via the [CDS VizieR service](https://vizier.cds.unistra.fr/).
It uses observations obtained with the Samuel Oschin Telescope at
Palomar Observatory as part of the [Zwicky Transient Facility](https://irsa.ipac.caltech.edu/Missions/ztf.html).
ZTF received support from the National Science Foundation under
grant AST-1440341 and the collaborating institutions. Caltech operates
the NASA/IPAC Infrared Science Archive under contract with NASA.
