# What the distance checks establish

## Contract and assumptions

The [public guide](../../cosmology.md#absorption-distances-and-lensing-grids)
gives the two domains. The [Python guards](../../../src/rastropy/_flat_distance.py)
check the exact type, integrand binding and model state, the runtime versions
and extension digests, array metadata or grid parameters, the enabled backend,
several original module bindings and the NumPy error policy. The
[Rust loop](../../../rust/src/flat_distance.rs) checks the model box, each
redshift or step, and the x86-64 Linux rounding and underflow controls. The GIL
is released only after taking a private copy. The input cannot be changed
concurrently. On refusal, the wrapper discards the entire partial calculation
and invokes the saved method with the caller's arguments. A delegated call
retains the reference method's own validation and exceptions.

Assume normal finite model construction and unmodified implementations,
including Python code, compiled dependencies and their globals before
import. Use the default unit registry, no instrumentation that changes
behavior, ordinary CPU math libraries, no mutation of the class, cosmology,
configuration or FP controls while computing, and sufficient memory.
Runtime fingerprints narrow the tested domain. They cannot establish
these assumptions in arbitrary processes.

## Source argument

Astropy's [radiation-free inverse expansion rate](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/scalar_inv_efuncs.pyx)
uses `pow(1 + z, 3)` and an exponent of −0.5 for the combined density.
[Absorption distance](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/base.py)
also multiplies the integrand by `(1 + z) ** 2`. Both integrands are
strictly positive on the admitted panels. The absolute integral estimate
is therefore the positive rule sum, with identical order and weights.
Rust keeps the powers, evaluates the embedded Gauss terms first and
accumulates the rescaled absolute deviation in node order. This follows
[SciPy's dqk21 and dqagse](https://github.com/scipy/scipy/blob/v1.17.1/scipy/integrate/__quadpack.c).
The [notice](../../../src/rastropy/THIRD_PARTY_NOTICES.txt) includes the
license for the adapted rule.

Write `a` for the first area, `e` for its estimated error, `s` for the
rescaled absolute deviation and `t = 1.49e-8 * max(1, a)`. Both SciPy
tolerances are 1.49e-8. Given matching rounded panel results, round-to-nearest
and the original default subdivision limit of 50, the following arguments apply.

* The initial roundoff test can flag an error only when `e > t` and
  `e <= 100 * epsilon * a`. The latter bound is below `t` since
  `100 * epsilon < 1.49e-8` and the panel areas are finite and nonnegative.
  Rust returns a single panel only for zero error or for `e != s` and
  `e < 0.999999 * t`. This implies the reference first return.
* Only absorption integrals may split. Require `e > 1.000001 * t`
  and `e != s`. At the first split, `errsum` starts at `e`. Keep the
  parentheses and round each operation in `(e + (left_error + right_error)) - e`.
  Return only when this is below 1e-8. The new reference bound is at least
  the absolute tolerance, even if the updated running area incurred cancellation.
  The roundoff counters cannot reach their limits after one split. On
  `[0, z]` with `z >= 1e-9` the midpoint is far from either endpoint.
  SciPy's final summation at `LINE115` adds the two positive subareas to
  zero, possibly in the opposite order. Their rounded sum agrees by
  commutativity. No extrapolation or deeper subdivision is reproduced here.
* For [adjacent lensing intervals](https://github.com/lenstronomy/lenstronomy/blob/v1.14.0/lenstronomy/Cosmo/cosmo_interp.py)
  the first ordinate is positive zero. Assuming matching integral and scale
  bits, the next ordinate is obtained by one rounded multiplication by the
  Hubble distance followed by one rounded addition to the preceding value.
  Induction gives equality at every node if neither implementation contracts
  or reorders those operations. The same NumPy grid and SciPy `interp1d`
  constructor supply interpolation and out-of-range behavior.
* The optional table stores one nonzero binary64 key and its result per
  occupied slot. Positive zero bypasses the table and the integral is zero.
  A direct hit reuses the value only on full bit equality. An empty slot or
  collision recomputes and replaces both fields. A refusal returns no array.
  Since each update leaves all other slots untouched and the table starts
  empty, the invariant holds for each accepted prefix.

## Mechanically checked implications

[prove.py](prove.py) asks Z3 for a witness to each precondition and then
for a counterexample to its conclusion. Three binary64 comparisons cover
the preceding branch implications for already-rounded errors and ordered
thresholds. Two bit-vector checks cover the 16-bit index and the one-slot
invariant with a deterministic uninterpreted function of the full key.
The proofs apply to those formulas. They assume the ordering of the
rounded thresholds, matching panel inputs and estimates and deterministic
evaluation for the same key. They do not verify generated machine code,
the accuracy of the quadrature, the implementation of `pow`, or Astropy's
Python and Cython code.

## Differential checks and open obligations

* [Absorption tests](../../../tests/test_flat_distance.py) compare output
  bytes, array flags, ownership, aliasing, model keys, input immutability,
  public signatures, warning categories and messages, exception types and
  messages. A search locates adjacent binary64 inputs with 21 and 63
  reference evaluations. Putting each at the final position checks that a
  near-threshold decision delegates even after a long eligible prefix.
* [Lensing tests](../../../tests/test_lensing_grids.py) compare interpolation
  abscissae, ordinates, reshaping, intermediate queries, Quantity values and
  units, object keys, shared references, mutation isolation, boundary errors,
  invalid grids, changed dependencies and class restoration. Both suites
  exercise disabled acceleration and unrelated contexts.
* The [audits](plan.json) compare all observed grids and scientific outputs
  for one seed. The [SDSS records](sdss.json) include one result digest per
  call. These are empirical observations. Equality of SHA-256 hashes is
  used as evidence of byte equality, subject to the collision assumption.
* Other seeds, dependency builds, general cosmologies, execution by copied
  contexts on the same thread, arbitrary monkeypatching, detailed tracebacks,
  warning source locations, transient FP status flags, object identities,
  pickling, resource exhaustion, Jupyter display machinery and arbitrary
  unobserved sampler state are outside these results. A scope changes a
  class binding temporarily and a local class is a subclass. This leaves
  full observational equivalence open even with matching numerical arrays.
