# Joint fit parity contract

## Eligible calls

[The fit scope](../../../src/rastropy/_gammapy_fits.py) installs a temporary
wrapper on the original Gammapy methods. The [joint option](../../../src/rastropy/_gammapy_joint.py)
requires the pinned Gammapy 2.2, Astropy 7.2.4, NumPy 2.5.5 and SciPy
1.18.1 profile, standard floating-point settings and an admitted release
extension. Source digests and selected live function identities are checked.
The eight-host fit used [4332bfd](https://github.com/BowangLan/rastropy/tree/4332bfde715c6d5a60ac89ecdae700ef7081ee0e).
The [scan revision](https://github.com/BowangLan/rastropy/tree/4057a6fa6af01f1781fef15975ba1574baff3e4b)
added explicit profile scans and support for float32 responses.

Use the main thread with exclusive synchronous access and unmodified
dependencies. Keep the response, masks, maps, energy axes, model graph,
units and fixed parameters unchanged for the call. No plugins, callbacks,
custom statistics, dynamic code replacement, user inspection of temporary
objects or concurrent access. User mutations between calls are allowed.

* Default Minuit `Fit.run`, or `Fit.stat_profile` on an actual model
  parameter with 2 to 65,536 explicit finite binary64 scan values and no
  reoptimization. Use 2 to 1,024 distinct standard ON/OFF spectrum datasets
  with one shared point source, no spatial or temporal model, no priors
  or penalties, a safe mask and no fit mask. The spectral model is a
  power law or exponential cutoff power law in TeV and differential
  flux per square centimetre, second and TeV.
* Each admitted evaluator uses a one-dimensional true-energy axis,
  exposure in square metres times seconds, an ordinary energy dispersion
  matrix and the default order of operations. The largest accepted grid
  has 1,048,576 true and 1,048,576 measured bins per axis. These limits
  are checks on existing arrays. They do not imply successful allocation
  of an arbitrary product of those sizes.
* Only the common energy grid can share an integral. Mismatched
  observations stay on their original path. Admission includes byte
  equality of a trial prediction and likelihood, and matching prediction
  strides and flags. A failed initial check leaves that observation with
  Gammapy through the remainder of this call.
* Multi-parameter covariance updates additionally require the
  `shared_model=True` covariance scope and its [checks](../development320/PROOF.md).
  Only disjoint, owned, materialized, ordered matrices of size 3 to 5
  qualify. The parent may be an integer zero matrix. Children must be
  binary64. The check declines linked parameters, negative parent
  variances, lazy storage, nonfinite values and out-of-range inputs.

## Argument and assumptions

[Gammapy](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/datasets/evaluator.py#L379-L444)
decides when an evaluation needs a new map, when only normalization
changed, and when to reuse the previous map. The scope temporarily
changes the method sequence only inside `compute_npred` and restores
the original list on return or exception. It retains one integral per
fit or scan, keyed by the entire current parameter vector in bytes.
The model object is shared. The grid unit and the bytes of all edges
must agree. Equality of these inputs implies equal spectral integrals
under the assumption that the stock function is deterministic and
has no other observable effects on the admitted domain.

Each observation retains its own exposure and energy dispersion
matrix. Astropy performs the exposure multiplication and conversion.
NumPy multiplies the same shape of matrices in the original order,
including big-endian FITS buffers with non-contiguous, unaligned rows.
A fit-private geometry is used only for new maps. Pre-existing prediction
maps are never overwritten. The [Rust WStat kernel](../../../rust/src/wstat.rs)
uses a ratio of one on the packed predicted counts. The [normalization
study](../development317/PROOF.md) covers its arithmetic limits.
NumPy still evaluates logarithms and sums in mask order. Gammapy runs
the solver, restores scan parameters and reduces the observation totals.

The [reference covariance update](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/modeling/covariance.py#L134-L152)
can change older arrays held by the caller. The joint lookup uses
[the existing Rust block routines](../../../rust/src/gammapy_covariance.rs)
to synchronize a scratch copy one diagonal at a time. A changed diagonal
clears that parameter's correlations, subject to NumPy's asymmetric
closeness rule. Updating a whole block in the same order overwrites
every element of the previous sky covariance. Repeating the same
diagonal writes is idempotent. Only after successful preparation does
the implementation write both older matrices, install two independent
copies of the parent matrix and update the parameter errors. The
returned covariance borrows the parent as in Gammapy.

## Proved and tested properties

[Z3](prove.py) verifies integer offset bounds, one step of an ordered
response product, last-key reuse for a pure integral, one step of the
correlation-clearing rule and an ordered reduction step given equal
operands. These statements are conditional mathematical lemmas.
They do not prove that all Python and Rust operations implement those
assumptions, nor that floating-point behavior, caches, warnings or
all optimizer trajectories are equivalent.

* The [independent audit](audit.py) observed the original Minuit
  likelihood function after every call on a stock and a scoped run.
  It compared all 244 parameter proposals, total statistics, 976
  observation records with current and cached predictions, masks,
  parameter snapshots and map identities, plus covariance arrays,
  previously held references, warnings and final fit output. The
  [digests](audit.json) summarize matched raw streams on one machine.
* The [differential tests](../../../tests/test_gammapy_joint.py) include
  scans with repeated, zero and changed normalizations, input mutations
  between calls, off-diagonal covariance updates, rejection without writes,
  explicit errors, failed preparation and restoration after an exception.
  The FITS fixture deliberately puts two padding bytes between rows.
* Full timed visits use the [same observation boundaries](../development332/PROOF.md)
  as the earlier study. Selected state, warnings and streams, rendered
  images and normalized products are checked within a host. Exact FITS
  checksums, generated names, timestamps, hidden allocation identities,
  private geometry caches, arbitrary memory pressure, traceback frames
  and cross-platform equivalence remain outside the claim.
