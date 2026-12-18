# Correctness of the CCDData option

[Astropy 7.2.4 reference](https://github.com/astropy/astropy/tree/v7.2.4/astropy/nddata) ·
[Dispatch and reconstruction](../../../src/rastropy/_ccd_arithmetic.py) ·
[Rust kernel](../../../rust/src/ccd_arithmetic.rs) ·
[Public API tests](../../../tests/test_ccd_arithmetic.py)

## Scope and reference behavior

The public entry point is `accelerate_uncertainties(ccd_arithmetic=True)`.
It inherits the [error propagation scope](../development284/PROOF.md),
including synchronous main-thread use, the backend switch and the
locked Astropy 7.2.4 sources. The current version guard allows NumPy
2.4.6 or 2.5.5. The measurements used 2.5.5. Assume ordinary unmodified
Astropy, NumPy, units and built-in bindings, default error settings and
no concurrent mutation, custom equivalencies, callbacks or instrumented
constructors. Binding and source checks catch some changes. They cannot
detect every runtime patch.

The fast arithmetic path accepts default positional instance calls to
`add`, `subtract`, `multiply` and `divide`. Use plain CCDData with no WCS,
PSF or extra instance fields, aligned native C-order float64 pixels,
two dimensions and 256 through 16,777,216 pixels. A mask is absent or
a same-shaped Boolean array. A standard deviation plane has the same
shape, layout and unit object, an intact parent link and ordinary
StdDevUncertainty storage. Optional flags are same-shaped arrays.
Units belong to the [allowlist](../../../src/rastropy/_uncertainty.py)
or scale-one composites with up to three such bases and integer powers
between −4 and 4. Addition and subtraction require equal units.

The other operand is a matching CCDData or a real scalar (Python float,
integer with bit length at most 52, NumPy float64 or scalar float64
Quantity with an admitted unit). Data and standard deviations permit
both zeros and magnitudes in [2⁻¹⁰⁰, 2¹⁰⁰). Divisors exclude zero.
The additional bit pattern `0x7ff8000000000000` represents a missing
standard deviation. Other NaNs, infinities and malformed planes fall
back. The copy path also accepts strided data and ordinary dictionaries
or OrderedDicts containing immutable scalar values or tuples under
string keys. Copying performs no arithmetic range check.

Unsupported calls go through the original Astropy method. The existing
inner standard deviation scope can still handle a supported propagation
during that call. The default option leaves the public CCDData methods
untouched. A scope exit restores only the bindings it owns and reports
conflicting replacements. A method captured before entry keeps its old
binding. A captured wrapper after exit delegates to Astropy.

## Conditional argument

Assume separate IEEE binary64 operations rounded to nearest with ties
to even, correctly rounded square root, no contraction or reassociation,
and the same scalar and array power rules as the pinned NumPy. The
[guard proof](../development313/PROOF.md) covers the finite magnitude
test and the designated missing word. Its single-plane square-root
argument applies to finite additive errors.

For an admitted pixel pair `x, y` at index i, the input shape checks
ensure x and every present error plane use index i. The second pixel
uses i or scalar index zero. The product of the output extents is
checked before allocation. Induction on the loop index shows each
output slot is written once, without a dependency on other pixels.
The pixel expression is exactly one binary operation. With error
planes s and t, absent terms contribute positive zero. Each operator
below rounds independently.

| Operation | Variance before square root |
|---|---|
| Add or subtract | `s² + t²` |
| Multiply | `(y² * s²) + (x² * t²)` |
| Divide | `((y² * s²) + (x² * t²)) / y⁴` |

The wrapper obtains scalar squares and fourth powers from the original
runtime. For finite ordinary inputs every nonzero squared term is at
least 2⁻²⁰⁰. Weighted products lie between 2⁻⁴⁰⁰ and 2⁴⁰⁰ inclusive.
Their sum is at most 2⁴⁰¹. With the checked positive fourth power,
nonzero quotient variances remain normal and finite. These bounds
exclude intermediate underflow and overflow. Given identical inputs
and rounded primitives this proves the finite loop recurrence, conditional
on the reference using the same expression. It gives no general proof
of Astropy's unit machinery or object construction.

## Observable state and evidence

Arithmetic returns a view over fresh pixel storage, newly owned errors
with the output as parent, the logical union or independent copy of
masks, empty ordered metadata and no flags. Copying keeps the unit and
flags references while allocating separate data, mask, metadata and
error storage. Tests inspect type, field order, unit, strides, ownership,
raw bytes, signed zeros, masks, flags, warnings and post-call mutation.
Failure cases include incompatible units, shape mismatch, zero division
and invalid keywords. The tests compare the exception class, message
and Astropy's module-level unit requirement flag, including the flag
state left by a failing reference call.

The [stock](stock.json) and [scoped](scoped.json) upstream runs had
identical test identities, outcomes and three warnings for 1,045
passing tests. The option handled 54 arithmetic calls, including 23
with uncertainties, and 96 copies. The [local replay](local.json)
checks the complete guide and every Palomar case on a second host.
The [verifier](verify.py) checks all 2,524 public invocations including
warm-up, the four execution paths, source and input digests, order,
observations, clocks and 64 deliberately corrupted records. Guide
outputs must match a complete [known CPU profile](../development284/reference.json)
and agree within each host.

This is empirical evidence for metadata and unit identity, NaN bit
propagation, warning behavior, restoration and the scientific products.
It does not prove universal object equivalence, exact exception traceback
locations, intermediate global state under reentrant code, externally
mutated unit caches, all CPU and NumPy combinations or unobserved
guide state. The 100× project target remains open.
