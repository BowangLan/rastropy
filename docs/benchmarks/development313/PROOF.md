# Independent errors in images with missing pixels

[Reference arithmetic](https://github.com/astropy/astropy/blob/v7.2.4/astropy/nddata/nduncertainty.py#L651-L985) ·
[Guards](../../../src/rastropy/_uncertainty.py) · [Kernel](../../../rust/src/uncertainty.rs) ·
[Symbolic checks](prove.py) · [Differential tests](../../../tests/test_uncertainties.py)

## Input domain

Keep the [original contract](../development284/PROOF.md) for exact
CCDData and NDDataRef parents, standard deviations, units, shapes,
correlation, layout, hardware, runtime and thread ownership. In
particular, errors have native binary64 storage and 4,096 to 16,777,216
entries. The usual finite magnitude range is [2⁻¹⁰⁰, 2¹⁰⁰) plus both
zeros. Only the left error plane may now contain the additional word
`0x7ff8000000000000`, and only when the right operand has no error
plane. This is CCDProc's missing standard deviation after a negative
count. The output keeps that bit pattern and position. No interpolation
or change to the pixel mask occurs.

The integer guard inspects all words before floating-point evaluation
of an error. A negative NaN, signaling NaN, extra payload bit, infinity
or out-of-range error sends the whole method to Astropy. The marker
exception never applies to weights or divisors. Invalid powers, a zero
divisor, non-default NumPy error handling and correlations retain the
reference path. The surrounding arithmetic on the data stays in Astropy.

## Conditional proof for a single error plane

Assume IEEE binary64 round-to-nearest ties-to-even, correctly rounded
multiplication and square root, no contraction and ordinary untrapped
floating-point operation. For a finite left error `s` and no right
error, adding or subtracting needs `sqrt(round(s²) + 0)`. Signed zeros
give positive zero. For nonzero `x = |s|` in the admitted range the
square stays normal and finite. At a power of two the square and
square root are exact.

Otherwise let `2^e < x < 2^(e+1)` and `U = 2^(e−52)`. Both immediate
neighbors of x are one U away. Write `x = m U` with integer
`2^52 < m < 2^53`. Since `x² < 2^(2e+2)`, rounding the square changes
it by at most `2^(2e−52) = 2^52 U²`. Its distances to the squared
lower and upper rounding midpoints are `(m−1/4) U²` and `(m+1/4) U²`.
Both exceed this bound. The correctly rounded square root therefore
returns exactly x. Taking the absolute value preserves the one allowed
positive NaN as well.

The Z3 script checks both modeled bit-vector guards over all 64-bit
words, the integer midpoint inequalities and the exponent bounds.
It assumes the arithmetic model above. It does not verify the compiled
machine code, NumPy implementation or the translation from Rust to Z3.

## Checks requiring the installed reference

For multiplication and division the kernel retains the separate
roundings of the squared error and scale, their product and any
division before the square root. A scalar square and the fourth power
still come from NumPy. In particular, squaring a rounded square can
give a different last bit. For a missing error, the kernel copies
the marker explicitly. The reference returning this same word without
a warning is an empirical property of the measured operations.

The differential cases compare raw bytes, shapes, strides, flags,
data types, masks, units, metadata, parent links, warnings, failures
and dispatch. They include read-only errors, scalar and image operands,
all-missing and mixed planes, invalid neighbors and mutation of the
returned result. Scope exit restores the original methods. The
[observer](../../../benchmarks/ccd_reduction.py) checks the guide's
recorded arrays, metadata, random state, streams, logs and selected
sharing relationships. The [runner](run.py) checks prepared detector
frames before and after each call, output isolation and error counts.

The measurements establish agreement on the recorded observations
within each host. Earlier stock guide results varied across processors.
The observer does not capture arbitrary object graphs, every warning
location, private caches or concurrent mutation. These tests give no
guarantee for untested platforms, scientific error models with
covariance, future releases or unobserved state.
