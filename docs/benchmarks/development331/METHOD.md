# When can a detector skip pixels?

Compare the same public CCDProc call with four iterations on the
[Palomar LFC exposure](https://doi.org/10.5281/zenodo.3254683)
and run the [complete guide](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
separately. The guide includes one pass of cosmic ray cleaning. It
cannot benefit from a smaller second pass. Keep it as a check on the
overhead of the new implementation. Only the guide counts as a project.

## Five processes on one logical CPU

| Process | Public call configuration |
|---|---|
| Stock | Original Astropy, CCDProc and Astro-SCRAPPY |
| Control | Independent repeat of stock |
| Previous | Rastropy with `accelerate_ccdproc()` |
| Current | Rastropy with `accelerate_ccdproc(fused_lacosmic=True)` |
| Baseline | Same fused option on [the prior commit](https://github.com/BowangLan/rastropy/commit/d81b967f9b2a77ee889f2545d3824c4c3f3973dc) |

All three Rastropy processes additionally use
`accelerate_uncertainties(ccd_arithmetic=True)` for the guide. The two
Rust builds use the same compiler, release settings and uv locks. Time
scope entry, each public call and scope exit. Exclude process startup,
imports, input preparation, garbage collection and output checks. Retain
the guide's intermediate observations inside the clock. For Palomar,
start with a read-only image in memory and time creation of the cleaned
CCDData and mask, including repair and conversion. Use the same exposure,
nested regions, gain 1.1, read noise 5 and clipping threshold 5 as in
[the tiled detector study](../development326/METHOD.md). Measure
512 × 544, 1,536 × 1,568 and 4,128 × 2,080 on separate runners. These
are correlated crops of one exposure.

## Checks and decision rule

Use [isolated workers](run.py) and the [balanced schedule](../development328/run.py).
Exclude one warm-up per process with dispatch recording. Require the
expected route and number of detector iterations, restored bindings and
agreement with stock on every observation, including warnings, metadata
and array digests. Compare with the archived independent stock profiles.
Require distinct builds for baseline and current.

Each ten-round block uses five shuffled cyclic sequences and their
reversals (seed 3282026). Each arm occupies each position twice and
follows every other arm twice. Use 40 guide rounds with three calls per
visit. Use 20 rounds each for medium and large and 10 for the full frame,
with one call per visit. Keep all timed rounds.

Report medians of visit means for wall and process time and maximum
process RSS including setup and verification. Compute the median of
paired ratios per round for stock/current, previous/current,
baseline/current and stock/control. Use 10,000 paired bootstrap draws
(seed 2842026) for central 95% intervals. Withhold speedups if the
stock/control interval extends outside 0.95–1.05. Require a median
above 1.05 and a lower bound above 1 for a clear gain, and a lower
bound of at least 100 for the project target. Retain slowdowns.
