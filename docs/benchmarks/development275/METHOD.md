# Cosmography and quasar distances

## Downstream task

Return to the [selected lenstronomy notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb).
The [earlier study](../development264/lensing/README.md) paired
hierArc 1.1.2 with lenstronomy 1.14.1 and recorded a real method lookup
failure. For this new environment use the preceding release,
[1.14.0](https://github.com/lenstronomy/lenstronomy/blob/v1.14.0/lenstronomy/Cosmo/kde_likelihood.py).
It defines the method that [hierArc 1.1.2](https://pypi.org/project/hierarc/1.1.2/)
uses. Keep the other version pins. No KDE alias, source repair,
substitute data or reduced chain. Preserve the earlier failure as an
outcome of that environment.

The [worker](consumer/chain.py) verifies the notebook SHA-256 via the
[existing extractor](../development264/lensing/replay.py). Replace the
install fallbacks with imports from the [locked project](consumer/uv.lock)
and inline plotting with Agg. Keep seed 41, three simulated lenses,
10,000 samples per mock posterior, 100 walkers, 100 burn-in steps and
100 production steps. The original likelihood, sampler and corner plot run
in each fresh process. Measure from immediately before context entry
through explicit RGBA drawing and context exit. Include model construction,
mock generation, the complete sampler and plotting. Exclude interpreter
startup, notebook parsing, initial imports, seeding and result hashing.
Report process CPU seconds for this interval and Linux peak RSS including
setup and observation. Emcee's progress display is unavailable in the
locked profile. Record its terminal diagnostic separately.

A diagnostic run over 80 likelihoods with CGS unit reuse enabled recorded
8,000 adjacent distance integrals inside lenstronomy's
[interpolation loop](https://github.com/lenstronomy/lenstronomy/blob/v1.14.0/lenstronomy/Cosmo/cosmo_interp.py).
The loop occupied 0.645 of 1.453 profiled seconds. Instrumentation affects
this fraction. It guided optimization and has no weight in the speed test.

## Acceptance and timing

* Run stock and the new implementation with an extra observer on
  `CosmoLikelihood.cosmo_instance`. Hash every constructed model's H0,
  matter and dark energy density, curvature, interpolation nodes, distances
  and reshaped values in order, including array layout. Verify the original
  class, shared references and restoration. These workers are unscored.
* Compare deterministic outputs in every worker against stock, including
  mock arrays, starting cosmology, density, labels, complete posterior and
  log probability arrays, plot pixels, final NumPy RNG state and collected
  warnings. Check sizes and finiteness. Reject drift or missing restoration.
* Use four arms in each of six rounds. **A** and **B** are independent
  stock Astropy workers without importing Rastropy. **C** uses the prior
  `reuse_density_units()` scope. **D** uses this scope and the new
  `accelerate_lensing()` scope. Check one density lookup per model and one
  native grid per interpolator. The primary ratio is A/D. C/D measures
  the additional benefit of replacing the distance loop. A/C retains
  the existing compiled-library baseline with the Python unit shortcut.
* Run on one Linux logical CPU, one worker at a time. Pin numerical
  libraries to one thread. Randomize a balanced four-arm Latin square
  followed by a random permutation and its reverse. Preserve every round.
  Each full worker starts cold with respect to its in-process caches.
  No repeats chosen on performance. No network calls inside the recipe.
* Report ratios of medians of elapsed nanoseconds. Resample the paired
  rounds together 10,000 times with NumPy generator seed 2752026.
  Summarize the 2.5th and 97.5th percentiles. Require A/B's interval
  inside [0.95, 1.05], a point ratio above 1.05 and a lower bound above
  one to call a gain. Require a lower bound of at least 100 to meet the
  speed threshold. Inconclusive controls override numerical ratios.
  These small-sample intervals are conditional on this machine and
  exchangeable rounds. No adjustment for multiple comparisons.
* The original lensing project retains its single slot in the
  [ten-project mix](../../workflow-mix.md). Equality of the recorded
  observations leaves unobserved object state and notebook infrastructure
  unresolved. No other project is represented by the mock systems.

## Additional original Astropy calls

Separately compute `FlatLambdaCDM(70, 0.3).absorption_distance(z)`
for the first 1,024 and 16,384 entries and all 105,783 entries of the
[SDSS DR7 quasar catalog](https://arxiv.org/abs/1004.1167).
The [pinned loader](../../../benchmarks/prepare_sdss_dr7.py) extracts the
spectroscopic redshift as float32. Widen to float64 for all arms. Include
the high-redshift tail. Overlapping prefixes, the cosmology and sizes are
experimental choices. This measures a vector of absorption distances to
the quasars. It makes no claim about survey completeness or identification
of absorption systems.

Prepare the input and models once. Compare stock, repeated stock, scoped
original Astropy and the local subclass. Time one entire method call
including scope entry and exit where applicable. Exclude data loading,
model construction and output checks. Use one warmup per arm then 12
measured rounds in three randomized balanced blocks per size in a
single process. Use the same paired decision rule. Require bitwise
equality of all numerical values, array state, original input state,
restored bindings and expected dispatch. These cases add no project votes.
