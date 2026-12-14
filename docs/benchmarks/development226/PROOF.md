# What the separation checks establish

## Contract

For the [degree domain](../../coordinates.md#degree-separations) the reference
is Astropy 7.2.4 on NumPy 2.5.5. The result is a fresh Astropy Angle in
degrees, with the reference shape, dtype and values. Strict comparisons
must preserve ties. A small absolute error can move an object across a
catalog boundary. The acceptance test therefore compares bytes, including
the sign of zero. There is no tolerance for candidate differences in the
new workload gates.

The scoped original class delegates frame preparation, including coordinate
conversion and origin policy, to Astropy. Only the helper that consumes
the prepared spherical components is wrapped. The local subclass uses the
same preparation for ordinary same-frame direction pairs. Inputs outside
the new guard go through the original helper or frame method. Existing
local non-degree pair operations and the global `angular_separation` have
their own numerical contracts in [coordinates](../../coordinates.md).
The local class still differs in identity and pickle representation.

## Conditional proof

[prove.py](prove.py) reads the installed reference function and the
archived [Rust kernel](../../../rust/src/vincenty.rs). It parses the three
reference assignments and three Rust vector pushes in their original
operator order. The expressions are restricted to names, indexed loads,
multiplications, additions and subtractions. Their source digests are
part of [MODEL.json](MODEL.json).

Take position k in an output of size N, with 1 ≤ N ≤ 16,000,000. A tile
starts at t = 65,536 floor(k / 65,536). Its length is the smaller of 65,536
and N − t. The solver checks that k − t is a valid lane and that two
different tiles cannot contain k. A single direction uses index zero.
A matching array uses the current global position. When the last tile
has length one these two local indices coincide.

For the expression check each input term is an arbitrary array of 32-bit
or 64-bit words in the promoted precision. Each arithmetic operator is
an arbitrary deterministic function on two words, shared by the reference
and the candidate. This preserves the order of each rounded operation
without assuming associativity or distributivity. It distinguishes
different signed zero encodings. For each of three broadcast modes and
two widths, Z3 finds no assignment that changes any one of the three
output words. Together with the tile checks these are 20 unsatisfiable
counterexample queries. Seven intentionally broken controls admit models.
The [preceding degree range model](../development225/prove.py) covers the
separate bit predicates used by the existing validator.

These claims concern a model. The correspondence between the two
languages' loads, lane indices, binding of operands, match arms and the
model is reviewed by inspection. The solver does not execute Python,
Rust, LLVM, NumPy or the extension. The claims require the same six
trigonometric operands after promotion and the same individual binary
operations, without contraction or reassociation. For the full result
we additionally require the same subtraction in degrees, radian scale,
precision of each latitude, hypot, atan2, and final Angle conversion.
The code leaves those operations to NumPy and Astropy. Equivalence of
different vector lengths, CPU dispatch, alignment and scalar paths for
all floating-point values remains unproved.

## What was measured

* The [293 focused tests](../../../tests/test_vincenty.py) include all
  16 pairs of endian and precision variants, original and local entry
  points, scalar and two-dimensional shapes, a full tile and a partial
  tile, poles, antipodes, coincident directions, subnormals, signed zeros
  and the float immediately below 360°. They inspect types, bytes, flags,
  strides, base type, no input aliasing, metadata, attributes, masks,
  representation cache keys and Angle normalization statistics. They
  compare selected failures by class and message and check warnings.
* Rejections include empty and strided storage, unsupported broadcasting,
  out-of-range values, NaN, masks, custom equivalencies, error modes,
  replaced hooks and disabled acceleration. The private PyO3 boundary also
  checks native dtype, contiguity, alignment and lengths. Shared borrows
  remain under the GIL and each output has its own allocation.
* [differential.py](differential.py) runs 384 generated pairs. The grid
  crosses both scalar directions and paired arrays, all precision pairs
  and sizes 7, 257, 2,053, 65,535, 65,536, 65,537, 131,072 and 131,073.
  The frame alternates by case. Each value is compared with strict
  thresholds at the reference distance and the adjacent representable
  values on both sides. The [prior wheel](../development225/REPORT.md)
  ran the same inputs. Reference bytes and input digests match across
  executions. The prior path used Rust in 72 cases, differed on 497,268
  of 22,131,360 distances and changed 81,342, 284,075 and 213,193 decisions
  at the lower, equal and upper cuts respectively. Its largest difference
  was about 9.95 × 10⁻¹⁴ degrees. The new path ran in all 384 cases and
  matched all 66,394,080 decisions, output bits and cache statistics.
  These thresholds probe rounding sensitivity. They are deliberately
  adversarial and give no estimate of error frequency in survey work.
* [limits.py](limits.py) compares fresh float32 inputs at 15,999,999,
  16,000,000 and 16,000,001 rows and a 16,000,000-row array ending in
  NaN. Only the first two cases accelerated. The last valid position is
  exactly the target. Angles, masks, flags, input hashes, warning lists
  and unit-cache counts agree in all four cases.
* The two upstream separation modules each ran as part of three
  142-test runs. The scoped class reached Rust 62 times across 32 tests.
  The reference and locally rewritten imports reached the new kernel zero
  times. The local upstream run checks compatibility. The focused tests
  and randomized probes establish local dispatch separately.
* [verify.py](verify.py) opens the retained input and output bytes.
  Independent half-angle calculations use float64 and a 0.00002° envelope
  for float32 inputs or 2 × 10⁻¹²° for the float64 synthetic tracks.
  Dot products check the SDSS and Crab cuts. These comparisons check the
  geometry independently. They do not relax candidate versus Astropy
  byte identity. The ZTF check separately uses Arrow list parent indices
  and a count per record to reconstruct epoch eligibility.

## State, failures and unresolved gaps

The two reference longitude differences each normalize the degree unit
twice. The fast path performs four real Angle cache accesses after the
numerical tile loop. Tests compare observed cache counters on completion.
No claim covers intermediate cache states during execution, traceback
line numbers, allocation failure or asynchronous interruption. Scopes
temporarily change method identities visible across the process. Nested
use, normal and exceptional exit, unrelated contexts, worker threads
and foreign replacements have targeted tests. Avoid concurrent input
mutation, external patches during execution, overlapping async scopes
and nonstandard floating-point environments.

An early guard rejected even the default cosmological redshift
equivalency. Removing the check admitted dimensionless-angle conversion
and produced a real parity failure. The final implementation permits
the standard redshift-only form and delegates the dimensionless case.
[Regression tests](../../../tests/test_vincenty.py) exercise both paths.
The [exploratory logs](raw/) retain failed assertions and the subsequent
checks. The initial full-suite failure concerned a two-point test that
required delegation. The updated test checks the Rust call and forced
Astropy fallback against the same reference, then keeps the pickle,
ECSV and specified error checks. Its change is the sole difference
between [first](tests.tar.gz) and [retested](retested.tar.gz) test sources.

A proof for every supported combination would still need to establish
the guard and all fallback effects, native compiler and ufunc behavior,
unit and representation side effects and the equivalence of all frame
conversions. Empirical evidence on the recorded host cannot discharge
those obligations for every machine or Astropy version.
