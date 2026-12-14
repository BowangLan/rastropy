# A finite membership argument for global mean clipping

[The executable comparison](finite_domain.py) covers every ordered sequence
of length eight over the exactly representable alphabet {0, 1, 4}. It uses
`cenfunc="mean"`, `stdfunc="std"`, `sigma=1.625`, five passes at most,
population variance and no input masks, growing mask or axis. One input
representation is a native little-endian float32 ndarray. The other is a
big-endian float32 Quantity with units of electrons per second. Each runs with
both values of `masked`, `copy=True` and `return_bounds=True`. The same
SigmaClip instance is reused across all vectors of a representation and
output mode. Each role starts with a fresh instance. The two roles are
ordinary Astropy and its original class inside the public scope.

## Exact decision

For a nonempty pass, write n for its size, S for its integer sum, Q for its
sum of squares and Z = nQ − S². The mean is S/n and the population standard
deviation is √Z/n. Membership in the closed interval is equivalent to

    64 (nx − S)² ≤ 169 Z.

Both sides are nonnegative. Multiplying the original absolute-deviation
comparison by 8n and squaring is reversible. The implementation of this
predicate uses arbitrary-precision Python integers. It never calls a
floating-point reducer. At least one observation has squared deviation no
greater than the average squared deviation, so this rule keeps at least one
sample. Each changing pass strictly decreases n.

For nonconstant passes the 140 possible triples of multiplicities with
2 ≤ n ≤ 8 give 420 comparisons, including tests against values already
rejected. Enumeration in `separations()` gives minimum absolute integer
difference 69. The distance from an alphabet value to its nearer endpoint
is bounded below by

    69 / (64 · 8² · (4 + (13/8) · 4)) = 69 / 43008 > 0.0016.

This follows by factoring the difference of squares, using |x − S/n| ≤ 4
and √Z/n ≤ 4. Constant populations have exactly representable mean, zero
variance and coincident bounds. The native guard declines that case.

## Floating-point assumptions and bound

Assume correctly rounded basic arithmetic and square root, round-to-nearest,
normal IEEE binary32 with no flush-to-zero, unit roundoff 2⁻²⁴, exact input
conversion, and the two-pass population algorithm. Sums of input samples
are exact integers up to 32. This bound allows the mean and the variance
division to occur in binary64 before rounding to binary32. It assumes no
unobserved mutations, callbacks, nonstandard unit conversions or changes
to the error policy. All nonzero intermediates relevant here are normal.

* Rounding the mean introduces absolute error below 2.5 × 10⁻⁷. Each
  deviation has error below 5 × 10⁻⁷ after the subtraction. Squaring a
  deviation and rounding the product gives error below 6 × 10⁻⁶.
* Each of at most n − 1 nontrivial additions of nonnegative squared terms
  has sum below 129 and error below 8 × 10⁻⁶. After division by n these
  addition errors contribute below 8 × 10⁻⁶. Allowing another 2 × 10⁻⁶
  for the division and cast keeps the variance error below 2 × 10⁻⁵.
* In a nonconstant population Z is the sum of squared differences over
  unordered pairs and is at least n − 1. Hence the true standard deviation
  is at least √7/8. Factoring the difference of squares bounds the error
  after square root and rounding by 6.2 × 10⁻⁵. Multiplication by 13/8,
  addition or subtraction of the mean and their roundings give absolute
  endpoint error below 0.00011.

The [independent verifier](verify.py) evaluates these upper bounds
using Python fractions, including a conservative binary64 rounding
followed by binary32 for division. It also verifies the separation for
every multiplicity triple and reconstructs the four stored result
digests from NumPy reductions. At each pass it compares the floating
predicate on all eight original samples to the integer rule.

The endpoint error is less than the minimum separation. Thus under the
assumptions, the computed interval and the integer rule classify every
alphabet value identically. Induction gives identical removal history,
iteration count, compact survivor order and mask from the final interval.
This also covers a stable pass and a pass at the iteration cap.

## What the program checks

[Recorded results](raw/finite.json) separately check the floating bound
bytes, dtype, unit identity, returned data, masks, input preservation,
bounds stored on the instance, iteration count, scope restoration and
dispatch. A digest covers results in lexicographic vector order.
The mathematical argument establishes decisions under the stated
arithmetic assumptions. It does not prove byte equality of the bounds,
library implementation details, exception behavior, all object state,
every float32 value, a different choice of sigma, or any larger domain.
Those require different arguments or differential evidence.
