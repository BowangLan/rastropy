# Cosmography and quasar distances

The [three-lens tutorial](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
completed on lenstronomy 1.14.0 and hierArc 1.1.2 with the original
likelihood and sampler. Median elapsed time went from **659.90 s to
145.76 s** with both scopes. Independent stock workers varied enough
to make the speed comparison **inconclusive**. The original lensing
project keeps one place in the [ten-project mix](../../workflow-mix.md)
and earns no 100× vote.

[Results](REPORT.md) · [Interactive comparisons](results.html) ·
[Protocol](METHOD.md) · [Reproduction](REPLAY.md) ·
[Proof and limitations](PROOF.md)

## What changed

The [previous study](../development264/lensing/README.md) preserves a
method lookup failure with lenstronomy 1.14.1 and a separate adapted
chain. The [1.14.0 implementation](https://github.com/lenstronomy/lenstronomy/blob/v1.14.0/lenstronomy/Cosmo/kde_likelihood.py)
supplies the method required by this hierArc version. This run needed
no alias. The [worker](consumer/chain.py) uses the existing notebook
extractor, imports from the locked environment and renders via Agg.

The candidate uses two explicit scopes. `reuse_density_units()` avoids
repeating Astropy's CGS search for each model. `accelerate_lensing()`
changes the optional downstream interpolator's private method while
the scope is active. It batches the 100 adjacent Astropy distance integrals
in each grid, preserving the accumulation order and SciPy interpolator.
For a script with the same packages and imports, run
`uv run python -m rastropy --scope reuse-density-units --scope lensing --audit script.py`.
See [supported environments and examples](../../cosmology.md#absorption-distances-and-lensing-grids).

## What was checked

* Two [audits](plan.json) matched the ordered trace of **17,939** models
  and interpolation grids, including their array layouts. Each combined
  worker recorded 17,939 native grids, zero refusals, one CGS search and
  restored class bindings. The [24 measured workers](notebook.json) all
  matched the audit's mock arrays, starting cosmology, complete 10,000 × 2
  posterior, log probabilities, plot pixels, labels, warnings and final
  random state. This is evidence for one seed and the recorded observations.
* The [execution log](execution.txt) preserves two interruptions during
  worker 22, with numbering starting at zero. Both commands exited with
  status 143 before producing that worker's record. The cause was not
  established. The [recovery driver](finish.py) checked the plan,
  first 22 workers, CPU, installation, inputs and code before completing
  the two outstanding workers in order. The checkout had advanced to
  `93f61c5` with tests and reporting changes. The package, original
  worker and wheel were unchanged. Every completed observation is included.
  Excluding the interrupted sixth round in a secondary analysis gives
  the same inconclusive control decision.
* The [SDSS DR7 calculation](sightlines.py) uses the original Astropy
  `FlatLambdaCDM.absorption_distance` method inside a separate scope or
  the local subclass. The [156 calls](sdss.json), including warmups,
  matched on numerical bytes, output properties and input state. For
  1,024 quasars the original-class scope measured **9.00×** (8.61–9.36×).
  For 16,384 and 105,783 quasars the descriptive ratios were 11.84× and
  16.28×. Both controls were inconclusive. The full catalog has 30,885
  distinct widened redshifts. This matters because the kernel can reuse
  identical redshifts within a call. No extra project votes are assigned
  to these overlapping prefixes.
* The [pinned decision rule](METHOD.md) applies before interpreting a
  speed ratio. Even an interval wholly above one cannot establish a gain
  when the two stock workers disagree beyond tolerance. These observations
  neither establish population coverage nor prove general behavioral parity.
