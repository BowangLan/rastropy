# Float32 grouped-reduction design and proof obligations

The 0.6 development implementation adds a separate guarded binary32 reducer in
`rust/src/grouped_f32.rs`. Its enabled reference configuration is NumPy 2.5.5,
the default 8192-byte ufunc buffer, and the default floating-error policy.
Other configurations delegate float32 columns to Astropy. The initial design
audit inspected `rust/src/grouped.rs`, `src/rastropy/table/grouped.py`, installed
Astropy 7.2.4 grouping/Column code, and NumPy 2.5.5 `_methods.py` and
`_function_base_impl.py`. NumPy's matching tagged C sources were
also read. Implementation evidence below is separate from that source audit;
neither establishes a speed or population-coverage claim.

## What the reference actually computes

Astropy's generic ColumnGroups aggregate calls each supplied reducer on each
group, collects its scalar results, constructs a Column, then transfers its
attributes. NumPy `_median` partitions in the original dtype and calls `mean`
on the selected one/two values, even for odd groups. `_mean` does not promote
float32 accumulation by default. `_var` uses a float32 sum and stores its mean
in float32, subtracts and squares in float32, performs another float32 sum,
and casts the divided result back to float32. `_std` then applies float32 sqrt.
Division dispatch also involves an integer count and explicit output/cast rules;
those details must be tested rather than assumed from Python scalar arithmetic.
Column's shape-changing ufunc wrapper returns the ndarray/scalar content;
aggregation dtype must be checked against Astropy, not inferred from the
median docstring's general promotion wording.

The C float32 sum uses float32 accumulators: a sequential branch below eight
items, eight interleaved accumulators through 128 items, and recursively split
blocks thereafter. The arithmetic reduction loop adds that result into its
outer accumulator. Port the entire effective reduction, including identities
and iterator chunks, rather than merely changing the existing helper's type.
[Pairwise source](https://raw.githubusercontent.com/numpy/numpy/v2.5.5/numpy/_core/src/umath/loops_utils.h.src),
[arithmetic loop](https://raw.githubusercontent.com/numpy/numpy/v2.5.5/numpy/_core/src/umath/loops_arithm_fp.dispatch.c.src).

Using the f64 kernel and casting its result cannot generally match variance/std.
For `[1, 1, 1+2**-23]` in float32, the rounded reference mean is 1, giving
variance approximately `2**-46/3`; higher-precision centering instead gives
approximately `2*2**-46/9`. This analytic example demonstrates that a cast is
not a general replacement. Finite
nonzero min/max values do survive exact f32→f64→f32 conversion; odd finite
median selection also does, subject to the mean's zero sign. Even median needs
the reference mean step: two float32 maxima overflow its float32 sum, whereas a
float64 average remains finite. Do not generalize agreement on bounded normal
median cases to warnings, extrema or subnormals.

## Implemented domain and routing

The separate `segmented_reduce_f32` binding takes aligned C-contiguous native
float32 values and intp boundaries, returning optional native float32 results.
Validate operation, dimensions and a strict complete nonempty partition before
indexing; independently check raw pointer alignment before constructing slices.
Own both snapshots before detach; median may reorder only that owned buffer.
The Python wrapper normalizes supported endian/layout variants with float32
`np.require(..., requirements=['C','A'])`, selects dtype per column, and retains
the current metadata/final table assembly and column-wide fallback.

Keep the existing exact Column/local-container/function-identity restrictions,
128-group threshold and 1–4096-row partitions. Keep MaskedColumn, Quantity,
custom reducers/classes, multidimensional columns and nondefault ddof/dtype/out/
where forms on Astropy. Preserve the default-error-policy guard. Sum/mean and
ufunc reduceat controls remain reference routes; this proposal adds none of them.

Accept finite normal float32 inputs and zeros, with `abs(x)<=2**50`;
reject nonfinite/subnormal inputs. That upper bound leaves ample headroom for
4096-term means and centered-square sums. Min/max select an input value and
delegate the whole column if any selected extremum is zero, as today. Median
uses f32 addition/division and an explicit compatible mean identity; guard any
underflow-sensitive selected-pair result until its exact behavior is validated.

Variance/std need separate f32 pairwise sums, an explicitly rounded f32 mean,
rounded f32 subtraction and multiplication, rounded variance, then f32 sqrt.
No sorting before these sums, FMA, reassociation or fast-math. Stage guards
should reject subnormal intermediate means, nonzero centered values below
`2**-63` before squaring, or a nonzero final division below f32 MIN_POSITIVE.
Use a wider precheck for risky operations, not a silently higher-precision
replacement for accepted arithmetic. Singleton/all-zero groups return positive
zero scatter. Nonzero constant and near-constant groups preserve all reference
rounding stages; they are not replaced with mathematical zero. An initial
conservative range guard was removed after exact-bit differential validation:
it rejected an entire observed payload column for a small number of quiet
groups. The float64 kernel retains its separate cancellation guard. Mixed columns preserve callback
order and expose no partial result from a rejected column.

Count division alone computes `(f64(numerator) / f64(intp_count)) as f32`,
matching the locked reference's integer-count promotion and float32 storage.
Accumulation, the stored mean, subtraction, squared deviations and final
variance remain float32. No float64-centered substitute is used. Both inputs
are owned before releasing the GIL, and rejected partial results are discarded.

## Empirical implementation evidence

On the recorded x86-64 CPython 3.12 / NumPy 2.5.5 environment, all 433 focused
tests passed against the rebuilt release extension. Accepted values are checked
by float32 bits, dtype and signed zero, together with keys, metadata, input
state, warnings and actual dispatch. The suite includes repeated 0.1, 17.3 and
0.023 through 4096 observations, one-to-256-ULP quiet samples, outliers,
unbalanced populations, sign/scale changes, and endian/strided/reversed/
unaligned/read-only storage. Reference nonzero variance for constant samples is
explicitly preserved. Numeric, layout, partition, policy and version guards
have separate fallback or private-failure cases.

The [observed ZTF audit](data-discovery/ztf-f32-quiet-audit.json) additionally
compared 8,532,120 private-kernel outputs across all five operations, both
photometry columns and all 853,212 selected instrumental groups, finding zero
bit/dtype/shape mismatches against exact-length NumPy matrices. All 14 batches
were accepted for each operation/column, covering 16,417,450 original selected
measurements. Another 220 actual-group scalar NumPy/Astropy checks matched
exactly. This audit bypasses public dispatch and container assembly; it is not
a public-workflow or speed measurement. Its linked reproducer, source/binary
hashes and limitations are recorded with the [ZTF recipe](ztf-benchmarks.md).

A separate [full public pipeline gate](data-discovery/ztf-public-catalog-gate.json)
passed on every selected measurement: Astropy, the candidate and the named
NumPy control produced 853,212 matching summaries with exact photometry bits,
dtypes, metadata and empty warning lists. Candidate grouping and both columns'
median/std reductions used Rust. This closes the private-versus-public check
for that one dataset and recipe; it supplies no timing or population claim.

These finite checks do not prove exact-bit equivalence over every admitted
float32 array, NumPy build or target. Fresh timings remain a separate
acceptance step; archived 0.5 measurements used the
earlier float64-only reduction implementation.

## Required tests and remaining obligations

* Compare public Astropy and rastropy outputs' dtype, byte order, raw float32
  bits/zero signs, keys, masks, column/table classes, metadata and order. Begin
  with exact-bit empirical targets for accepted outputs; no inherited f64
  tolerance or unannounced float32 tolerance. A later numerical budget needs an
  explicit contract and conservative domain, not a weakened test assertion.
* Cover group lengths 1,2,3,7,8,9,15,16,17,127,128,129,255,256,257,4095,4096,
  varying partitions, 127/128 groups, empty/invalid partitions and oversized
  groups. Use cancellation-heavy permutations and distinct updates to one group
  to verify sum order and group independence. Check altered NumPy buffer sizes:
  iterator chunking/casting can change the effective reduction tree; delegate
  unverified settings instead of assuming the helper alone guarantees parity.
* Cover all ±0 permutations, subnormal/min-normal nextafter neighbors, largest
  finite values, finite inputs whose median sum or squared deviations overflow,
  exact constants such as repeated float32(0.1), nearly constant photometry,
  opposing signs and powers of two. Test NaN/±inf in a late group and verify
  single full-column reference recomputation, warnings and no input mutation.
* Exercise warn/ignore/raise/call/log policies, warning category/message/count,
  late numeric fallback and unsupported-column omission. Rust does not implement
  NumPy's warning machinery; hazardous inputs should delegate before arithmetic
  whose flags/messages would be observable. Foreign floating environment/FTZ
  behavior and hardware sqrt are platform obligations, not solved by dtype.
* Test readonly/strided/unaligned/big-endian f32, direct native dtype/layout and
  boundary errors, mask-free versus masked payloads, mixed f32/f64/Quantity
  columns, exact snapshots/no aliasing, repeated calls, changed data/indices,
  backend disable and per-column dispatch evidence. Keep existing class/storage
  identity and serialization gaps explicit.

For finite nonzero extrema, value selection has a direct integer-bit/order
argument. Signed-zero min/max must remain guarded because NumPy's SIMD/scalar
paths have hardware-specific tie selection.
[Min/max source](https://raw.githubusercontent.com/numpy/numpy/v2.5.5/numpy/_core/src/umath/loops_minmax.dispatch.c.src).
For sqrt, NumPy also distinguishes SIMD/scalar hardware paths.
[Unary source](https://raw.githubusercontent.com/numpy/numpy/v2.5.5/numpy/_core/src/umath/loops_unary_fp.dispatch.c.src).
Matching a specified operation tree is mechanical reasoning conditional on
IEEE-754/compiler/iterator behavior, not a machine proof of public equivalence.
Future profiling must include actual ZTF float32 magnitudes/errors, fallback
fractions and whole source/band pipelines before deciding whether to enable it.
