# Correctness of angular offsets

## Observable contract

Use ordinary unmodified Astropy 7.2.4, NumPy 2.5.5 and PyERFA 2.0.1.5
on the guarded little-endian profile. The [Python route](../../../src/rastropy/_sky_offsets.py)
accepts exact Astropy or local SkyCoords containing direction-only ICRS
or Galactic data in the same frame. No extra frame attributes, distance,
differentials or nonstandard display representation. The origin is a
scalar or has the target shape. Target rank is zero through three with
1 to 2²⁶ elements. Require valid finite directions in ordinary contiguous,
aligned native float32 or float64 longitude and latitude arrays in degrees
or radians. Some valid inputs can still fall back, including a float32
pole whose rounded radians exceed the binary64 pole.

Standard `SkyCoord.info` on the coordinate itself is allowed. Constructing
a coordinate from an existing one can attach this descriptor's metadata
to both objects. The route inspects only already-present state. A copied
info object can lack its weak parent reference until first access.
Tests cover both states, including names, descriptions and nested metadata,
by comparing object identity, parent binding, attribute contents and
cache changes. Extra instance fields still force reference evaluation.

The expected result is a two-element tuple of writable Astropy `Angle`
views in degrees. Longitude uses the local signed convention with
−180° included and +180° excluded. Latitude is within ±90°. Each
component has its own storage with the corresponding `Longitude` or
`Latitude` base. No mutation of input angle storage or returned
aliases to it is permitted. Repeated evaluation should preserve
Astropy's representation-cache behavior.

The first cold call retains Astropy's registration of the frame,
graph path and ERFA converters. The [geometry scope](../../solar-geometry.md)
checks ownership and public bindings. The offset route requires the
ordinary cached single-edge transform and checks its matrix function.
It keeps frame equivalence, sky-offset construction and generic frame
attribute preparation, including the resulting representation-cache
effects. A declined native kernel discards both private arrays and
finishes the transform using the already constructed frame. Other
unsupported cases use the original public method. Independently eligible
inner geometry operations can still run in the scope.

Ordinary stable inputs, intact frame and representation caches,
default floating-point error handling, normal rounding and sufficient
memory are assumed. Invalid memory views, concurrent mutation, fabricated
frames, undetected private monkeypatches, user callbacks that modify
state during dispatch and exotic floating-point environments are outside
this contract. The guards check specific conditions.
Other changes can escape detection.

## Proved statements

[prove.py](prove.py) checks 17 solver obligations. Each has satisfiable
premises and an unsatisfiable negated conclusion. The proofs concern
integer indices and real arithmetic.

* The [shared chunk lemmas](../development279/prove.py) cover worker
  count, tail coverage, bounds and disjoint writes. Additional index
  lemmas cover the flat step for singleton and larger trailing axes,
  uniqueness and bounds of `k*n+i` in the four rotation rows, the byte
  limit of 2³¹ for these rows and disjoint cases for the 9-element and
  4n-element layouts.
* For s, c equal to sine and cosine of origin longitude and t, d the
  sine and cosine of negative origin latitude, the product of the two
  real rotations has rows `(dc, ds, −t)`, `(−s, c, 0)` and `(tc, ts, d)`.
  Assuming both pairs have unit norm, this maps the origin to
  `(1, 0, 0)`. A polynomial identity certifies preservation of squared
  length under the same assumptions.
* For a positive period and input within a half-turn of zero, wrapping
  first into the positive and then into the signed interval preserves
  the angle modulo a turn. The positive half-turn maps to the lower
  endpoint.

These are properties of the model. Connecting the model to the
[Rust implementation](../../../rust/src/geometry.rs) requires review of
its shape checks, borrow lifetimes, arithmetic order and conversions.
There is no machine-checked proof of that connection or of PyO3,
allocation, cache transitions, libm, NumPy trigonometry or ERFA.

## Empirically checked behavior

For a scalar origin the implementation calls the registered matrix
function. For pairs it asks NumPy for four full trigonometric rows
and evaluates the sparse matrix entries in Rust. The target's
float32 radians are rounded before promotion. The kernel converts
to Cartesian coordinates, evaluates the ordered row products and
computes polar angles. The separate longitude wraps in radians and
degrees preserve intermediate rounding steps. A mathematically
equivalent direct signed angle can have different low bits.

[Tests](../../../tests/test_sky_offsets.py) compare bytes, storage,
strides, base classes, units, writeability, cache keys and cached
representations. Cases include scalar and paired data, both frames,
two units and widths, singleton and higher ranks, signed zeros,
antipodes, poles, neighboring floats, long arrays, read-only inputs,
worker limits and mutation followed by cache clearing. They test
cold registration in a fresh interpreter, changed transforms and
bindings, saved aliases, thread ownership, dispatch disablement and
scope exit after exceptions.

The [mixed precision check](boundaries.py) varies longitude and latitude
units and storage widths independently for both endpoints. It checks
3,072 combinations on 530 targets each, including explicitly rounded
float32 poles. Of these, 2,560 use the fused kernel and 512 use
reference handling. The comparison includes warnings and exact
angle bytes for each call.

Reference cases include incompatible frames and shapes, distance,
motion, extra attributes, unsupported units, empties, non-finite
data and invalid arguments. The tests compare exception class and
arguments, warning categories and messages, or successful outputs.
[Buffer tests](../../../tests/test_native_buffers.py) also exercise
private native boundaries. Invalid private layouts and worker counts
raise `ValueError`. Refused arithmetic returns `None` to the wrapper.

The [upstream replay](upstream.py) uses fresh processes with and without
the geometry scope. In [nine installed suites](upstream.json), each
had 1,137 passes, one skipped optional Regions comparison, one known
expected failure and one remote-data deselection. Test phases, outcomes,
deselections and 37 warning records matched. The scoped run recorded 11
native offset calls. These suites test many operations, so their total
is not an offset-specific count.

The [public measurements](REPORT.md) observed exact within-host equality
across all 1,116 calls, including the first traced visit. The independent
[local replay](replay.json) compared 57 calls with the same requirement.
No tolerance was applied to compare a candidate with stock.

## Cross-machine separation discrepancy

One of the eleven full-workflow products differed between the local
and timed stock builds, the angular separation from Astropy's
`match_to_catalog_sky`. It is computed before `spherical_offsets_to`.
The selected indices, chord distances, Boolean selections, identifiers,
offsets, milliarcsecond conversions and medians were identical.

A [second public stock run](https://github.com/BowangLan/rastropy/actions/runs/50152235415)
ran [reference.py](reference.py) in default and restricted NumPy CPU
modes. It used the same NumPy extension digest as the local control.
The following differences compare **default stock arrays on the two
control machines**. The last column identifies which public control
reproduced the corresponding timed stock separation digest.

| Size | Rows differing | Largest difference in degrees | Largest ULP gap | Timed digest reproduced by |
|---|---:|---:|---:|---|
| Medium | 4,546 | 2.221 × 10⁻¹⁶ or less | 2 | Restricted |
| Large | 46,895 | 2.221 × 10⁻¹⁶ or less | 2 | Default |
| Super | 182,139 | 2.221 × 10⁻¹⁶ or less | 2 | Default |

The restricted process disables detected NumPy dispatch targets above
the baseline. On the public control machine this changed 2, 2 and 3
values respectively by at most one ULP. On the local machine it changed
none. This accounts for the two public profiles. It does **not** fully
explain the larger difference between machines. ULP distances here
use ordered bit patterns of finite nonnegative binary64 values. No
new equality tolerance follows from these observed maxima. The
root cause of the remaining host variation, unsampled direction
combinations, all supported platform builds and exhaustive
floating-point equivalence remain open.
