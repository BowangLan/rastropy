# Spectral equivalency contract and evidence

The [Python adapter](../../../src/rastropy/_spectral.py) and
[Rust kernel](../../../rust/src/spectral.rs) target the numerical
converter returned by Astropy 7.2.4 on CPython 3.12 and NumPy 2.5.5.
A full, formal equivalence result for Astropy is **open**. The argument
below separates finite arithmetic and layout claims from observed behavior.

## Selection and call order

The owner temporarily wraps the original `UnitBase.to`, leaving
`get_converter` and Quantity methods in place. For a candidate array
the adapter does the same `self.get_converter(Unit(other), equivalencies)`
resolution as Astropy once. This preserves ordering of custom, local and
global equivalencies, converter lookup failures and one-shot iterables.
If the numerical guard declines, the already selected converter receives
the original data. The fast path checks the inner converter code identity,
its closure layout, defining module and callback code identity. Spectral
lambdas must be nested in Astropy's factory and have a recognized arithmetic
sequence. Named density closures must be nested in its density factory.
A similarly named function or a user callback with the same formula
retains ordinary evaluation.

The adapter admits standard Unit, PrefixUnit, IrreducibleUnit and
CompositeUnit objects. Quantities still go through Astropy's original
view constructors, converters and class-specific behavior. The scope
checks owner, thread and backend at call time. It restores the previous
binding unless it has been replaced externally. The wrapper is visible
during the scope. Use normal library bindings, ordinary registries,
synchronous code, immutable inputs during each call, sufficient memory
and no concurrent edits to the environment or floating-point controls.
Changes to private closures, arbitrary instrumentation and Python tracing,
resource failures, floating-point status flags and cross-platform
bitwise agreement remain outside this argument.

## Bounds and arithmetic

* A real converter has the form `f(value / scale1) * scale2`. The
  division and multiplication apply even when an intermediate is
  dimensionless. For admitted real scales and constants the guard
  requires ordinary Python floats for both conversion scales and
  float or float64 for the callback constants. Ordinary float64
  inputs use the same ordered binary64 operations. The special
  scalar shortcut for scale1 equal to one is exact for every admitted
  value, including signed zero.
* For binary32 input the first divisor is a Python float, which NumPy
  casts to float32 for this operation. Rust rounds the divisor and
  quotient to float32 before widening that quotient to float64. A
  scalar spectral callback must promote at its first operation.
  Cases such as a pure Python reciprocal or multiplication by two pi
  before a second operation can retain float32 and are declined.
  Density paths require float64 axis arithmetic. Cubic photon-density
  conversions, unsupported axis units and custom axis classes also
  decline.
* Finite outputs are required by construction. Exponent checks use
  integer bits so nonfinite and subnormal inputs can be rejected
  without a floating comparison. For float64 inputs the unbiased
  exponents of nonzero data are in [−244,244], axes in [−96,96]
  and scales and constants in [−124,124]. Axes, divisors and
  coefficients cannot be zero. Signed zero data are accepted except
  for a reciprocal. For float32 the input scale is further bounded
  to [−100,100] in binary exponent. For a normal numerator and
  rounded normal denominator the exponent difference must have
  magnitude at most 124. Thus the quotient magnitude lies within
  [2⁻¹²⁵,2¹²⁵]. [proof.py](proof.py) checks all 64,516 pairs of
  normal exponent fields and admits 47,746 at this step.
* For binary64 use symmetric magnitude bounds [2⁻ᵇ,2ᵇ] for nonzero
  values. The product or quotient of terms bounded by a and b lies
  within the bound a + b. Round-to-nearest preserves the interval
  when the endpoints are representable powers of two. The largest
  required bound is 245 + 125 + 2×97 + 125 + 125 = 814. These
  operations stay in normal binary64 range. This reasoning assumes
  ordinary IEEE arithmetic, gradual underflow and no reassociation.
  The bounds leave the machine code and NumPy's chosen dtype on other
  builds unproved.
* For example the forward energy conversion evaluates
  `x * ((w * w) / c_Aps)` in that order. The inverse divides by the
  same factor. The photon conversion `(x * (w * w)) / c_Aps` has
  different rounding points and its own implementation. Repeated
  trailing grids of up to 1,048,576 values may reuse the first
  factor within a single call. It is recomputed for the next call.
  Agreement of NumPy's square with a binary64 multiply and of its
  divisions with the compiler's operations is empirically tested.

## Layout and state

Input values must be native, aligned, C-contiguous ordinary arrays
without dtype metadata, rank 1–6 and 4,096 through 67,108,864 elements.
Float64 reciprocal conversions with a nonunit first scale require
at least 1,048,576 elements. The positive, nonempty trailing dimensions
must exactly match the float64 grid shape for density conversion.
The grid may come from a Quantity, SpectralQuantity, SpectralCoord
or the loaded Specutils SpectralAxis inheriting the standard method.
The adapter uses the reference `to_value` in the already requested unit,
Angstrom or Hz. The guarded data are read-only during the Rust call
with the GIL held. An owning C-order NumPy array receives the result.

Flattening an exact suffix gives complete contiguous rows of width w.
For row i and column j the source and destination offset is iw + j
and the corresponding grid index is j. [Z3](raw/proof.json) found
no counterexample for the flattened element and byte-span bounds over
the stated integer domain. The rank and suffix checks implying this
model, the buffer lifetime, and the final NumPy object state are
reviewed separately. They are outside the solver's claim.

## Empirical comparison

The [397 spectral tests](../../../tests/test_spectral.py) compare
array bytes, dtype, shape, strides, flags, base chain, class, unit,
mask and input state. For object arrays the harness compares element
types and values. The cases include all 20 directed spectral pairs,
all 33 exported density entries in both directions and two precisions,
live grid mutation, shape mismatch, order of registered callbacks,
readonly and unaligned inputs, malformed equivalencies, signed zero,
late NaNs, overflows and exception policies. They compare warning
categories, text and source locations, exception classes and messages,
saved aliases, context nesting and worker isolation. The
[focused suite](raw/focus.log) also runs 160 private buffer tests.
The [Rust tests](raw/rust2.log) and
[upstream unit suites](raw/upstream2.log) supplement these observations.

The [reference worker](raw/reference.jsonl) did not import Rastropy.
The [gate](raw/gate.jsonl) and [measurement](raw/measure.jsonl)
compare all recorded arrays by SHA-256, layout, units, class, masks,
uncertainty and target metadata. The [second calculation](oracle.py)
uses raw file offsets, the FITS sign convention for masks, explicit
reference constants and chunked NumPy evaluation without importing
Astropy, Specutils or Rastropy. It matched every tested digest in
[the reconstruction](raw/oracle.json). It shares NumPy with the
reference, so it cannot rule out correlated arithmetic errors. No
claim covers all WCS internals, private caches, every possible
equivalency or all downstream science pipelines.

## Recorded corrections

The first [object-array differential](raw/first.log) compared pointer
bytes. Comparing the actual elements resolved this test error. The initial
[upstream run](raw/upstream-first.log) omitted the parent Astropy
fixture for thread switching. The corrected invocation uses Astropy's
own fixture in both runs. The [first reference attempt](raw/reference-first.log)
requested memory mapping for a scaled FITS mask. The timed driver reads
that product without memory mapping. A [verifier mutation](raw/verifier-first.log)
set a warmup turn to its existing value of −1. The corrected test
uses a distinct invalid turn. All of these diagnostics are preserved.
No timing round was dropped or replaced.
