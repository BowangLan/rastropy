# Parity obligations for Cartesian arithmetic

## Domain

The accelerated path covers addition and subtraction of exact Astropy
`CartesianRepresentation` instances, without differentials or custom
state. It reads the live x, y and z components, including those of
packed representations. Inputs may overlap and may be read-only.
Eligible operands have matching shapes or one scalar position. A
non-scalar has one to three dimensions of length at least two, with
4,096 to 67,108,864 positions. All three components have aligned
native binary64 values in logical C order with stride 8 or 24 bytes.
Exact Quantity and Distance components can coexist. Length conversion
supports mm, cm, m, km, au, lyr, pc, kpc and Mpc. Ordinary Quantity
components may also share the same unit object. Distinct units outside
that list, custom subclasses, nondefault NumPy error modes and unsupported
layouts delegate to Astropy.

The [runtime requirements](../../solar-geometry.md#scope-and-limits)
apply. Assume valid ndarray storage, no mutation of borrowed data
during a call, the stock unit registry and classes, sufficient memory,
round-to-nearest binary64 with gradual underflow and the pinned versions
of Astropy, NumPy and pyerfa. Only the owning main-thread context can
use the kernel. Other threads and contexts continue through the
original method.

## Conditional reasoning

1. The reference combines corresponding components. For an identical
   unit the right value needs no conversion. For admitted length pairs
   the standard Astropy converter first obtains `right.unit._to(left.unit)`,
   then multiplies by that positive scale. No equivalency search is
   needed. Each axis has its own scale. A reversed subtraction exchanges
   operands **before** selecting axes and scales.
2. The kernel rejects finite magnitudes above 2⁴⁰⁰ and scales outside
   [10⁻²⁶, 10²⁶]. Since 10²⁶ < 2⁸⁷, the scaled value is bounded by
   2⁴⁸⁷ and the sum or difference by 2⁴⁸⁸. Neither operation can overflow.
   Each multiplication rounds before the add or subtract. Multiplication
   by one preserves finite binary64 values including the sign of zero.
   Under these arithmetic assumptions the finite operations reproduce
   the reference order per value. A unit test includes a cancellation
   that would fail with a fused multiply-add.
3. For each chunk, row `k` maps to `offset + k` for a full operand or
   row zero for a scalar. The input lengths and three disjoint output
   lengths are checked before processing. The chunks partition each
   output and do not share writable elements. Every component is
   initialized on success. A decline discards all private arrays,
   including completed chunks, before calling the original. No input
   is written. Result storage uses three independently owned arrays.
4. A signaling NaN, infinity, or two different quiet NaN encodings
   in one coordinate pair triggers delegation. A unique quiet NaN is
   copied without arithmetic. Propagation of its payload in the stock
   NumPy implementation is an empirical assumption. It is not a general
   IEEE guarantee.

## Checked behavior and open gaps

The [Z3 checks](prove.py) establish the partition claim for one to
eight workers, scalar indexing, the two supported byte strides and the
quiet NaN selection rule in an integer and bit-vector model. They do
not check compiled machine code or prove NumPy's behavior. The
[boundary comparison](qualify.py) exercises every ordered pair of
the nine length units in both operations and checks the maximum-size
result against batches of the original Astropy arithmetic.

The first implementation admitted all nine units in Python but its
native scale guard rejected the two mm and Mpc directions. The unit
sweep exposed the resulting `ValueError`. The expanded scale bounds
above cover both directions. The regression suite includes both.

The [tests](../../../tests/test_cartesian_translation.py) compare bytes,
signed zeros, class, unit identity, flags, shape, strides, base ownership,
aliasing, mutability, operand preservation, warnings and exceptions.
They exercise changed bindings, saved methods, nested scopes, other
contexts and threads, failure restoration, late declines and invalid
native buffers. The gallery compares the observations in the
[protocol](METHOD.md) on one host. Exact map and plot hashes are
finite evidence. They cannot prove correctness for all frames, all
floating-point inputs, every SunPy transformation, or other hosts.

Open obligations include the behavior of unobserved Astropy caches,
arbitrary monkeypatches, class introspection, C floating-point status
flags, traceback locations and concurrent mutation. Missing storage
and invalid buffer exporters are outside the assumptions. Unsupported
inputs use the reference method and its usual resource limits.
