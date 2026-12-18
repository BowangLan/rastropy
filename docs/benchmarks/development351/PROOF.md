# What is preserved during a Minuit fit?

[Method](METHOD.md) · [Results](REPORT.md) · [Library tests](../../../tests/test_gammapy_optimizer.py) · [Source](../../../src/rastropy/_gammapy_batch.py)

## Contract and exclusions

Use the [locked consumer](../development292/consumer/uv.lock) with
Gammapy 2.2, Astropy 7.2.4, iminuit 2.33.0 and the tested release
extension. The option is off by default. It applies during a synchronous
`Fit.optimize`, including calls from `Fit.run`. Use the standard Minuit
setup, no trace, one thread, no user callbacks and no changes to inputs,
classes, bindings, NumPy error settings or process state during a fit.
The scope temporarily changes process-wide Python bindings.

* Supply 2–1,024 distinct `SpectrumDatasetOnOff` observations with
  one shared sky model and one free, dimensionless linear normalization.
  No priors, penalties, spatial or temporal components or separate fit mask.
  Evaluators must be distinct, current and cached. Require a common
  response normalization anchor, 1–8,192 energy bins per observation,
  identical widths and at most 1,048,576 bins overall.
* The [individual WStat checks](../../../src/rastropy/_gammapy_fits.py)
  also apply. This includes standard maps, scalar parameters, bounded
  finite trial values and a successful reference evaluation. The
  [shared variance checks](../development320/PROOF.md) apply when a
  parent covariance exists. A first successful per-observation sum must
  match the proposed batch bit for bit. The check is repeated after
  recalibration at the anchor. A declined batch uses the existing
  per-observation implementation, which can in turn defer to Gammapy.
* The optimizer retains its own Minuit object. On setup the wrapper
  temporarily replaces the function on one verified likelihood instance,
  leaving `Datasets.stat_sum` and `MinuitLikelihood.fcn` intact. The
  function still receives the same updated parameter factors. A
  `finally` block restores the borrowed binding and the setup function on
  success or exception if each still holds the installed replacement.
  This matters if a caller later changes counts or reuses a fit.

## What the proofs establish

The [solver script](prove.py) runs [five reduction lemmas](../development337/PROOF.md)
and two additional checks. The restoration lemma models a heap keyed by
object slot. For distinct original and temporary bindings, installing
and conditionally removing the temporary one gives the starting heap
with any one independent edit preserved. An edit to that same slot
must use a value different from the temporary binding. The lemma
applies separately to the backend and retained likelihood. It assumes
execution reaches the cleanup code.

The publication lemma models one arbitrary prediction pixel as 64 bits.
On a change, write either to a fresh prediction or to one already known
to be private. Both must be disjoint from the entering prediction and
the response template. On no change the current bits must already equal
the expected prediction. The solver verifies the new pixel, preservation
of both external pixels and induction of the disjointness invariant.
This model assumes the computed bits are correct and the old map is
never recycled as private.

If each per-bin term and mask agrees, the [Rust reduction](../../../rust/src/wstat.rs)
uses one masked sum per observation and accumulates them in dataset order.
If the optimizer starts with identical state and each objective returns
identical bits and effects, a deterministic optimizer makes the same next
choice. Induction then yields the same trial sequence and termination.
The proofs cover the abstract steps only. Neither agreement of all
terms nor determinism of every compiled numerical backend follows
from those lemmas.

## Empirical evidence

* The [untimed observer](audit.py) recorded 2,690 objective returns
  in 132 fits. Of these, 2,556 used a batch. All 10,760 observation
  records matched. At each return the comparison covers the objective,
  normalization, factor, error, frozen flag, maps, cache values,
  pre-existing predictions, covariance arrays and selected identities.
  The observer checked that all 132 retained likelihoods again referred
  to the original bound method. [Stock records](stock.json.gz) and
  [Rastropy records](current.json.gz) include trial boundaries and warnings.
  [Verification](verify.py) compares the decompressed records and
  recomputes the [column digests](audit.json). The [local pilot](pilot.json)
  measured the same evaluation count for every fit without recording
  the objective returns. Its timings are excluded from the comparison.
  The hosted counts appear in the [host table](REPORT.md#timed-visits-by-host).
  The difference from the local run is unresolved. We require the same
  evaluation count for each fit within a host, with no assumption that
  hosts must follow the same optimizer trajectory.
* The 64 tutorial visits compare within host at 19 checkpoints, eight
  plots, captured streams, warnings, two final statistics, five normalized
  products and each selected fit's evaluation count. The standalone
  [108 visits](SCALING.md) separately compare fit status, counts, values,
  warnings, Minuit and model covariance, prediction and cache arrays.
  The tutorial and standalone records retain warmups.
* The local Gammapy and WStat suite passed 462 tests. The 30 optimizer
  cases include later callback use after input edits, bounded and
  ineligible trials, disabled caches, custom setup and exceptional exit.
  The [installed upstream tests](upstream.py) had [identical outcomes](suite.json)
  in two processes. Both passed 24 and skipped five parameterizations
  requiring Sherpa. No native dispatch was observed in that suite, so
  it checks compatibility of the inactive path.

## Remaining gaps

A different NumPy log loop, alignment, floating-point environment or
reduction tree can change later bits even after a successful first
trial. The audit covers selected public and internal state on these
inputs. Intermediate object allocation, unrecorded aliases, byte identity
of unnormalized files, arbitrary warning origins, private tracing
hooks, resource exhaustion, other package versions and concurrent calls
remain outside the evidence. A universal Python or binary equivalence
claim would require discharging those additional obligations.
