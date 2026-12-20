# ZScale sample selection and observable behavior

[Rust](../../../rust/src/zscale.rs) chooses the pixel words used by
[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/interval.py#L321-L382).
The [Python adapter](../../../src/rastropy/_zscale.py) passes them back to
the installed method. This optimizes a call to `get_limits`. It does not
approximate the fitted slope or change the sample budget.

## Qualified calls

Use the [image limits scope](../../image-limits.md#zscale-display-limits)
on the main thread in its owning context on the checked Linux x86-64
CPython build. The tests cover CPython 3.11 with NumPy 2.4.6 and 3.12
and 3.13 with 2.5.5. The implementation checks those two NumPy versions,
Astropy 7.2.4, the digest of `interval.py`, available bindings, ordinary
floating point environment, default NumPy error modes and no error callback.
Use unmodified packages, no concurrent changes to arrays or code, enough
address space and readable memory for every referenced pixel.

* The class must be exactly `ZScaleInterval` with the standard processing
  method. Ordinary Python integers are required for `n_samples` (1 to
  65,536), `min_npixels` and `max_iterations`. Contrast, rejection limit
  and `krej` may be integers or finite Python or NumPy binary64 scalars.
  Some such states trigger failures in Astropy. They retain the same fit.
* Arrays have 65,536 to 2³⁰ elements in C order, without dtype metadata.
  Accepted types are plain ndarray, NumPy MaskedArray and Astropy
  MaskedNDArray. Data must be an ordinary ndarray of the same shape and
  dtype. Integer words span 1, 2, 4 and 8 bytes, signed or unsigned.
  Floats are IEEE binary32 or binary64. Both byte orders are eligible,
  as are unaligned and read-only views. A supplied mask must be absent,
  NumPy's no-mask sentinel or a matching contiguous boolean ndarray.
* Outside these rules the wrapper gives the original argument to Astropy.
  A previously captured bound method still calls Astropy. Owner exit,
  including exceptional exit, restores class methods while leaving a
  third party's later rebinding in place. Explicit disable, other threads
  and inactive contexts use the reference.

## Why the sample ranks agree

Write `n` for the number of unmasked finite pixels in C order and `m`
for the sample budget. Astropy takes every `s`-th element of the compacted
sequence starting at zero and truncates to `m` elements. The integer
implementation uses `s = max(1, floor(n/m))`. The output length is
`k = min(n,m)`. If `n < m` the stride is one. Otherwise `m·s ≤ n`, so
each of the first `m` requests is in bounds. A second application to these
`k` valid words uses stride one and retains every one. This also covers
an empty selection, for which the original min/max access raises IndexError.

The reference computes a Python float division before truncation. Assume
correct rounding to nearest binary64. Inputs are exactly representable.
An integral quotient is exact. Otherwise the distance to either adjacent
integer is at least `1/m`, while the absolute rounding error multiplied by
`m` is at most `n·2⁻⁵³ < 1`. Truncation therefore gives the same quotient.
There is no subnormal nonzero quotient under the bounds.

For unmasked integers, offsets are available directly. For other arrays
the first pass counts eligible words per block of at most 256. An integer
test on the float exponent rejects either infinity and all NaNs, without
converting the fraction or changing zero signs. Mask bytes equal to zero
are valid. The count vector uses two bytes per block. If all words qualify
the direct path applies.

For the second pass, `before` counts valid words preceding this block.
The next outstanding rank is a nonnegative multiple of `s` at least
`before`, or the budget is exhausted. Initially both counters are zero.
If the rank is beyond the block, no later rank is inside it. A full block
maps each rank directly to `rank − before`. Within a partial block, an
invalid word changes neither counter. An eligible word advances the valid
prefix by one. Only a match copies that word and advances the requested
rank by `s`. The scan can stop once no outstanding rank is in the block.
Using the saved block count to advance `before` reestablishes the invariant.
At exhaustion `k·s ≤ n` and all `k` ranks have been emitted in order.
The raw bytes of each selected word, including endian representation, are
copied unchanged. Input and output cannot alias.

[28 solver checks](prove.py) discharge arithmetic, exponent, width and local
invariant implications, conditional on their premises. Correct rounding,
the induction above and correspondence between code and model are separate
arguments. These are not a machine proof of the compiled extension, NumPy
or the entire display pipeline.

## What was exercised

* [Rust tests](../../../rust/src/zscale.rs) exhaust every mask of lengths
  1 through 10 with budgets 1 through length plus one. Larger cases cover
  empty, full and partial blocks, both float byte orders and malformed buffers.
* [Python comparisons](../../../tests/test_zscale.py) check exact selected
  bytes against the original compact-then-slice sequence and compare final
  types, dtype, shape, bit patterns, error type and message, warning sequence,
  caller pixels, masks and interval state. Cases include stride boundaries,
  very sparse inputs, signaling NaNs, signed zeros, 85 generated arrays,
  zero iterations, custom bindings, output arrays, nesting and threads.
* [A deterministic screen](screen.py) uses each possible high 16-bit prefix
  for each tested dtype and byte order. At widths above 16 bits, it tries
  four suffix patterns. On each of three Python versions, 52 arrays yielded
  1,092 exact sample comparisons and 780 exact fit comparisons, with 72
  matching warnings. It checks actual Rust dispatch.
* [Installed tests](upstream.py) run six visualization modules once per
  backend and compare the recorded phase outcomes. On each tested Python
  version 258 passed and three skipped. The nine observed ZScale calls
  there are **fallback checks** on small inputs.
* [Preview tests](../../../tests/test_zscale_sheet.py) exercise signed,
  pseudo-unsigned and float FITS inputs, per-frame and shared limits, pixel
  orientation, padding, NaNs, clipping, decoded image bytes, identical PNG
  files, CLI arguments and overwrite protection.

## Remaining obligations

The fit uses a fresh contiguous sample where the original may sort a
strided view into a private copy. Equal-key order, signed-zero handling,
floating-point reductions, BLAS behavior and exact returned scalar types
are checked empirically. A different NumPy sort, alignment, compiler or
BLAS can change results. Warning locations and traceback frames can differ.
Memory exhaustion, interpreter tracing, concurrent mutation, exotic masks,
altered private attributes and third-party patches present at initial import
are outside the claim. The maximum array size follows from the bounds and
has no exhaustive end-to-end test.

## Recheck

After a release build on Python 3.12 with uv, run from the repository root.

```bash
study=docs/benchmarks/development375
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
run=(uv run --locked --no-sync --with matplotlib==3.11.2 --with pillow==13.0.0 python -B)
"${run[@]}" -m pytest -q tests/test_zscale.py tests/test_zscale_sheet.py
out=$(mktemp -d)
for arm in stock scope; do
    "${run[@]}" "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
