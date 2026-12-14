# Which behaviors have evidence

The reference is the original Astropy 7.2.4 constructor with NumPy
2.5.5 on CPython 3.12. The [usage guide](../../coordinate-batches.md)
defines the two interfaces. The scope retains the original SkyCoord type,
including aliases obtained before entry. With the alternate import, compare
the local subclass with that same reference, allowing the documented
difference in class identity. The algorithms live in the
[Rust extension](../../../rust/src/sky_batch.rs), the
[Python guards and frame builder](../../../src/rastropy/coordinates/_batch.py)
and the [local constructor](../../../src/rastropy/coordinates/__init__.py).

## Conditional argument for numeric values

Assume IEEE-754 binary32 or binary64 storage, real NumPy objects with
valid buffers and truthful flags, and no writes during validation or
copying. Use the standard native dtype descriptors and fresh, unmodified
Astropy classes, coordinate graph, unit registry and descriptors. The
scope assumes main-thread use, no competing installation, tracing,
interruption or concurrent mutation, and sufficient memory. The checks
for changed methods and mappings reject specific modifications. They
cannot rule out every possible monkey patch, forged object or private
cache inconsistency.

1. **Numeric domain.** For a nonnegative IEEE value with zero sign bit,
   unsigned bit order increases with magnitude across subnormals and
   normals. Every infinity and NaN magnitude is greater than the encoding
   of either finite degree bound. Both bounds are exactly representable.
   Comparing the full word with the encoding of 360 and additionally
   accepting the isolated sign bit gives the half-open longitude interval
   with both zero signs. Clearing the sign bit and comparing inclusively
   with 90 gives exactly the closed latitude interval. Reading the bits
   avoids arithmetic on signaling NaNs. These are arguments for all bit
   patterns in the two formats, conditional on correct buffer access.
2. **Pairs.** Rank, shape, format, alignment, size and contiguity checks
   precede the native read. Each reduction starts at true and ANDs the
   predicate for every element. By induction, success means all elements
   of both buffers satisfy the corresponding bound. A rejected pair
   leaves the original arguments available to Astropy. There is no
   clipping, modulo operation, cast or imputation in the accelerated path.
3. **Lists.** Exact homogeneous float64 direction objects contribute one
   row per scalar or vector element. For a prefix of length p, the
   collector requires the next length n to satisfy
   0 < n ≤ 16,000,000 − p. The next prefix is p + n and the append
   leaves the old prefix intact. Induction gives the original component
   bits at offsets p through p + n − 1. A rejected member discards the
   private partial buffers. The [earlier index argument](../development223/PROOF.md)
   also covers stacking and concatenation.
4. **Ownership.** Given NumPy's same-dtype copy semantics and the
   standard subclass finalizers, copying each admitted component into
   its own angle preserves its bits and separates it from the source and
   the other component. This holds even when the two inputs are the same
   array. The original initializer receives a fresh frame with
   `copy=False` only after those copies. Explicit caller requests for
   `copy=False` retain Astropy's own behavior.

This establishes conditional properties of the predicates, ordering
and data movement. It is a mathematical argument by inspection. There
is no machine-checked equivalence proof of the Rust binding, Astropy
initialization or the Python programs.

## Object and state obligations

For ordinary ICRS or Galactic coordinates with two degree components,
the [reference parser](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sky_coordinate_parsers.py)
needs no nontrivial unit conversion or longitude reduction on the
accepted values. The fast path allocates the exact unit spherical
representation, installs owned Longitude and Latitude arrays, leaves
the differential mapping empty, calls the real frame constructor and
materializes the same representation information. It uses the original
[SkyCoord initializer](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sky_coordinate.py)
on the frame. Building this representation depends on private Astropy
layout and is version gated.

The [degree tests](../../../tests/test_sky_degree_columns.py) compare
shape, scalar status, flags, strides, dtype, component classes, dictionary
key order, wrap identity, cache entry identity, copy isolation, warnings,
exception type and message, formatting, pickle round trips and Cartesian
values after mutation. They exercise the scope and alternate import,
both precisions and frames, positional and named arguments, units,
quantities, zero-dimensional and read-only inputs, both signs of zero,
poles, adjacent representable values and subnormals. They also cover
wrong units, broadcasting, masks, striding, unaligned data, byte order,
NaNs including signaling payloads, changed class mappings, disable
controls and a changed input on repeated calls. The
[batch tests](../../../tests/test_sky_batch.py) check frame, input info,
assignment, alias, scope restoration, warning and NumPy behavior.

The cached angle normalizer is observable. On these versions, successful
numeric pairs make six unit lookups. List construction makes 4N + 2S + 4
for N entries and S scalar promotions. Two calls come from the owned
copies and the remainder are dispatched through the real cache. Scalar
promotions for the legacy helper are replayed only after its warning
path succeeds. Cold/warm comparisons support these counts empirically.
The [first failures](raw/degree.log) caught four scalar cases that were
missing normalization calls. The [earlier fixture failure](raw/initial.log)
counted an unrelated now-accelerated constructor inside an explicit
output test. The updated test creates the input before starting that
measurement.

The [first limit run](raw/limits.log) caught a separate startup problem.
Constructing the scope first imported the coordinates package, which
computed two unused rotation matrices. An [empty scope](raw/limits.json)
showed 14 extra unit-cache hits before entry. The corrected build records
transform identities at import and computes the coordinate basis only
when an eligible transform needs it. Two new subprocess tests start
without importing Rastropy coordinates and compare the first scope and
first constructor to the reference with empty and primed caches. The
[limit driver](final/limits.py) also records two empty scopes. Both
builds check public results at 16,000,000 rows, reference delegation at
16,000,001 and the exact ValueError for a final latitude one ULP above
90°. These checks include both precisions and unchanged input digests.

## Independent checks and remaining gaps

* The [auditor](verify.py) regenerates synthetic columns, parses SDSS by
  fixed byte offsets, tests the sky mask via a Cartesian dot product,
  checks redshift selection, and checks distances via a haversine
  calculation with a 10⁻¹² degree upper error requirement. It requires
  identical rank order and a minimum gap over twice that bound. This
  comparison is separate from bit-for-bit comparisons with Astropy.
* The [H.E.S.S. driver](hess.py) compares Gammapy events, coordinate
  metadata, separation bytes, masks, inputs, warnings and method
  restoration. The auditor reads the original big-endian binary table
  directly and tests the field mask independently. Exact angular
  distances here are compared between implementations. Only their
  threshold classification has an independent astronomical check.
* The [random differential driver](differential.py) checks lists, stacks
  and concatenation over 120 draws and 221,378 positions. Its logs can
  contain NumPy formatting warnings while examining state outside the
  operation. Both actual operations must emit no warnings on each draw.
  The [known warning discrepancy](../development223/PROOF.md#unresolved-observations)
  on some other NumPy inputs remains open. Partly initialized storage in
  reference assembly can make warning behavior allocator-dependent.
* No equivalence claim covers traceback locations, warning filenames,
  floating-point status bits, import bookkeeping, allocation order,
  concurrent observers of temporary method replacement, arbitrary
  mutations of private state or identity of serialized bytes. The
  alternate class changes exact type and pickle identity. Astropy may
  restore an original class on table serialization. The explicit scope
  remains optional and other APIs can still dispatch to Astropy.
* The experiments cover finite inputs and operations actually exercised.
  Hash checks detect accidental edits assuming SHA-256 collision
  resistance. They do not establish authenticity against someone able
  to rewrite the programs and their expected digests together.
