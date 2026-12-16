# Two-part day arithmetic

## Contract

For eligible arguments to Astropy 7.2.4 `day_frac(a, b, factor, divisor)`,
preserve both output words, including signs of zero. Keep the NumPy
scalar or array type, layout, ownership and non-aliasing. Preserve the
caller’s inputs. A declined operation runs the original function with
the original arguments. A failed element rejects the entire native
result. The [scope](../../../src/rastropy/time/_scales.py) leaves public
`Time` and `TimeDelta` objects under Astropy’s control, including format,
scale, masking, precision, cache lifetime, indexing and mutation.

This contract covers the additional `time.day_scalar` and `time.day_array`
paths in [arithmetic.rs](../../../rust/src/time_scale/arithmetic.rs).
The [existing large-array path](../../../rust/src/time_scale.rs) retains
priority, including its restricted byte-order conversion for FITS columns.

* Require synchronous scope ownership on the main thread, acceleration
  enabled, intact math and native bindings, default NumPy error policy,
  no error callback, and a buffer size of 8192. The qualified runtime
  uses CPython 3.12, Astropy 7.2.4, NumPy 2.5.5, PyERFA 2.0.1.5 and ERFA
  2.0.1 on Linux x86-64. Assume ordinary unmodified libraries and no
  concurrent mutation of data, callables or arithmetic state.
* Accept exact Python floats, NumPy binary64 scalars and ordinary
  native-endian aligned C-contiguous binary64 arrays without dtype
  metadata. Rank ranges from zero through six. A non-scalar result
  needs between one and 2²⁶ elements. Shapes must broadcast.
* Each part is signed zero or has magnitude in [2⁻²⁰⁰, 2⁴³).
  Supply at most one scale. Its magnitude lies in [2⁻⁴⁰, 2⁴⁰),
  with signed zero additionally accepted for multiplication. Reject
  a scaled high word of magnitude at least 2⁴⁴. The largest unscaled
  sum, twice the predecessor of 2⁴³, is strictly below 2⁴⁴.
* Assume valid NumPy buffers, successful allocations, binary64
  round-to-nearest-even, gradual underflow, no contraction, reassociation
  or extended intermediate precision. The native entry points check
  the floating-point environment. Hardware exception flags, traceback
  frames, introspection of wrappers and signal timing are outside the claim.

## Checked statements

[prove.py](prove.py) checks 54 obligations with Z3 4.15.4. Each query
requires a satisfiable domain and an unsatisfiable negation. A timeout or
an unknown answer fails. A single query for the whole rounding range
returned unknown. Splitting that range by exponent allowed all checks
to finish without restricting any mantissa bit.

| Count | What the model establishes |
|---:|---|
| 46 | With binary64 nearest-even operations, add 2⁵² to the magnitude, subtract 2⁵², and restore the sign. The result equals rounding to an integer, including zero sign, for magnitudes below ½ and each exponent from −1 through 43. |
| 1 | For finite arguments the product of the fraction and the sign of its residual equals ½ exactly in the two cases tested by `finish_day`. |
| 1 | Masking the sign bit and testing the encoded exponent implements the stated scale interval with signed zeros. Division separately excludes both zeros. |
| 3 | A flat input of length one indexes zero. An equal-length input indexes the output position. Both accesses are in bounds, including the shared length-one case. |
| 3 | Folding compatible axes yields an extent compatible with each operand. Extending a valid row-major prefix offset preserves bounds. Two output buffers together occupy at most 1 GiB of element storage. |

These are proofs of formulas in the model. They assume the supplied
domains. They do not establish that Rust, LLVM, ndarray, NumPy or the
Python dispatcher implement the model in every environment.

## Correspondence argument

The [Astropy reference](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/utils.py)
uses two compensated sums around a product or quotient. Compare each
rounded operation independently. Write `sum(x, y)` for the high and
residual words computed with the same subtractions as `two_sum`.
Both product implementations split both operands with 134217729 and
subtract the high product and cross terms in the same order.

1. Set `(s, e) = sum(a, b)`. Addition goes straight to normalization.
2. For multiplication by `c`, form `(p, l) = product(s, c)` and
   `sum(p, l + e*c)`. Keep the low word of the scale.
3. For division, compute `q = s/c`, `(p, l) = product(q, c)` and
   `(r, f) = sum(s, -p)`. The next sum is
   `sum(q, (r + ((f + e) - l))/c)`. This order matters near ties.
4. With the resulting pair `(s, e)`, round `s` to a day, compute
   `(r, tail) = sum(s - day, e)` and round `r + 2*tail` only for
   the two outward half-way residuals. Otherwise round `r`. Add
   that correction to the day and return `(day, (s - day) + e)`.
   For example, Astropy returns `(0., 0.5)` on dividing the pair
   `(1., 2**-54)` by two. Rounding the exact rational value once
   would give a different day.

With compatible positive dimensions each input extent is one or the
output extent. Equal products imply that every extent agrees after
left padding with ones. The flat loop is therefore valid. Other inputs
use ndarray broadcasting. The integer model checks a single offset
induction step. Correct traversal and alignment checks in the binding
and the bounds on every intermediate prior to rounding remain review
and testing obligations. The model does not prove the complete floating
point computation or the equivalence of Python-visible state and errors.

## Differential evidence

* [domain.py](domain.py) compares 5,054,464 output pairs with both words
  checked byte for byte. It checks shapes, strides, flags, warning-free
  execution, native dispatch and scope restoration. The [record](domain.json)
  includes cancellation, signed zero, exponents spread across the accepted
  ranges, half days, neighboring floats and small residuals. These are
  deterministic samples, with some repeated inputs.
* [Arithmetic tests](../../../tests/test_day_arithmetic.py) check
  boundaries, metadata, aliasing, incompatible shapes, division by zero,
  warning messages, error policy, exception types and messages, nested
  scopes, other threads, copied contexts, changed helpers, cached reads
  and writes. [Buffer tests](../../../tests/test_native_buffers.py)
  exercise unaligned arrays and read-only inputs at the Rust boundary.
  [Example tests](../../../tests/test_kepler_windows.py) cover the
  half-open cycle interval and the output table.
* The [installed test comparison](../development277/upstream.py) ran
  stock and accelerated Astropy in separate processes. The [local
  record](upstream.json) matched 992 outcomes in each process, including
  960 passes, 23 skips and 9 expected failures, plus 12 warnings.
  Six remote cases were excluded. The scope used the new operations
  33,128 times. The earlier interrupted local run yielded no result.
  Skips and expected failures provide no evidence of scientific correctness.

Run these checks from the repository root after building the release
extension with uv. Use the locked 3.12 environment.

```sh
study=docs/benchmarks/development282
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/domain.py" | cmp - "$study/domain.json"
uv run --locked --no-sync python -m pytest -q tests/test_{day_arithmetic,time_scales,kepler_windows,native_buffers}.py
uv run --locked --no-sync python -B docs/benchmarks/development277/upstream.py
```
