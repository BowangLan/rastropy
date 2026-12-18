# Proof obligations for tiled CCD arithmetic

[Original domain and behavior](../development327/PROOF.md) ·
[Kernel](../../../rust/src/ccd_arithmetic.rs) · [Tests](../../../tests/test_ccd_arithmetic.py) ·
[Symbolic checks](prove.py) · [Measured cases](METHOD.md)

The option, public input guards, admitted units, mask operations, error
formulas and object construction are unchanged. The earlier assumptions
about the locked Astropy and NumPy versions, ordinary units, array storage,
floating-point mode, synchronous use and absence of concurrent modification
remain necessary. Scope entry still reads the source files. It reuses only
the exact bytes that previously passed the pinned SHA-256 check. A same-size
edit with unchanged timestamps must fail even on a warm entry. No array,
calculated output or scientific input is cached between calls.

## Indexing and writes

Let n be the checked product of the output dimensions, between 2 and
16,777,216 in the private kernel. Public inputs have at least 256 pixels.
For each destination index i, the block starts at 384 times the integer
quotient of i by 384. Its end is the smaller of n and that start plus
384. The offset is i minus the start. The [Z3 script](prove.py) rules out
counterexamples to the following integer claims throughout that interval.

* Every i belongs to exactly one block with a valid offset.
* Every sliced plane can use that offset. Scalar right operands and their
  powers use index zero. The dense case reads i even when its final
  block has length one. Broadcast selection uses the original length.
* Even the end byte offset of an output plane fits a signed 32-bit index.

Rust's checked shape product, original plane length checks and chunk
iterator connect these integer claims to the implementation. The
solver checks the equations. It does not verify compiled Rust or PyO3.

The two NumPy allocations are exclusive C-order arrays of primitive
float64 values. The kernel borrows only `MaybeUninit<f64>` slots before
publication. This avoids a separate zero fill. A block's range checks
finish before any numeric expression on that block. A failed check drops
the unexposed arrays and returns control to the reference implementation.
An earlier accepted block cannot modify the inputs. This argument assumes
ordinary NumPy allocation and deallocation of non-object buffers and
exclusive output storage. Neither Python callbacks nor a GIL release
occur in the loop.

Inductively, after a successful block every earlier pixel and every
present output error has been written once. The ordinary arithmetic
branch writes one pixel and one error when errors are present. The
single-error additive branch writes the error before continuing.
Without errors there is no error allocation. At successful return the
blocks exhaust both output slices. Unexpected panics and allocation
failure behavior are outside the argument.

## Values

The existing [integer range and rounding proof](../development313/PROOF.md)
applies to one error on either side of addition or subtraction.
Rounding a normal squared error followed by a correctly rounded square
root gives its absolute value within the admitted range. Adding zero
has no effect on a finite positive square. The two signed zeros yield
positive zero. The permitted quiet NaN word has its sign bit clear and
survives absolute value unchanged. Its identity under the reference
square and square root remains an empirical CPU assumption.

All other expressions preserve the earlier operand order, explicit
roundings and NumPy scalar powers. The AVX2 entry is selected only after
runtime feature detection. It invokes the same block algorithm as the
portable implementation. There is no reciprocal approximation or
reduction across pixels. Under the original arithmetic assumptions,
the per-index recurrence is unchanged. Native tests exercise the
portable implementation and detected path, including a dense singleton
tail and asymmetric uncertainties.

## Empirical coverage and remaining gaps

The [Python suite](../../../tests/test_ccd_arithmetic.py) compares original
and scoped calls with both operands, all four operations, every error and
mask presence pattern, scalar quantities, strided copies, and invalid
arguments. It checks exact output state including raw bytes, layout, mask,
parent links, warnings, exceptions, mutations and restoration. The seeded
binary64 matrix adds 576 cases spanning the admitted exponent range.
Additional tests reject a signaling NaN in each of the five inputs on
both sides of block boundaries. A late zero divisor checks that the
reference warnings and complete result survive fallback.

The [stock](stock.json) and [accelerated](scoped.json) upstream runs each
passed the same 1,045 tests with the same three warnings. The scope
handled 54 arithmetic operations and 96 copies. The independent
[replay](local.json) reproduced the earlier observations byte for byte
for the guide and all 12 Palomar cases. The [verifier](verify.py)
checks both release identities, archive digests, the balanced order,
every observation digest, route, warning, clock and high-water memory
record. It rejects 19 corruptions per tier.

These observations cannot establish behavior on every CPU, unobserved
Astropy internals, arbitrary unit registry modifications, allocator
exhaustion or reentrant callbacks. Bitwise parity outside the tested
versions and complete application acceleration remain open.
