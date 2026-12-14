# Exposure reductions · correctness argument and open obligations

[How to use the API](../../exposure-reductions.md) · [Benchmark design](design.md) ·
[Measured results](REPORT.md) · [Offline checks](REPRODUCE.md)

## Reference and domain

The tests compare Astropy 7.2.4, NumPy 2.5.5 and CCDProc 2.5.1 on
CPython 3.12.16, Linux x86-64. The reference behavior comes from
[Astropy's implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/sigma_clipping.py)
and [CCDProc's Combiner](https://github.com/astropy/ccdproc/blob/2.5.1/ccdproc/combiner.py).
The [public documentation](https://docs.astropy.org/en/stable/api/astropy.stats.SigmaClippedStats.html)
describes the original object. The
[Python adapter sources](source.json) and [locked consumer](consumer.lock.txt)
pin the inputs to this study.

The [numeric contract](../../exposure-reductions.md#common-numerical-limits)
specifies shape and arithmetic limits. Use default NumPy error and
buffer settings, round to nearest with ties to even, gradual underflow
and masked hardware exceptions. Assume stable, authentic module
bindings and code, valid ordinary NumPy buffers, enough memory and no
concurrent native writer. Python class bindings are checked at scope
entry. The adapter checks selected functions, identities, defaults,
array layouts and runtime settings. A hostile or arbitrarily modified
interpreter lies outside this argument. Supplying an unusual callable,
unit or class can invoke behavior that these checks do not model.

## Computation and invariants

The [kernel](../../../rust/src/exposure.rs) operates on aligned,
native-order float64 stacks. For `P` positions per frame and a fixed
position `p`, its sample at frame `j` is the element `j * P + p`.
A tile has at most 512 positions. Tiling partitions the positions
and preserves the order of the exposures within each position.
A nonzero mask byte or a quiet NaN excludes a sample from the
reduction. The mask is read as unsigned bytes to support noncanonical
boolean representations. Out-of-range magnitudes, signaling NaNs or
infinity anywhere in the stack cause the native call to decline.
The reference then handles warnings and failure semantics.

For each lane and every prefix of `j` frames, the count is the number
of unmasked, non-NaN values seen so far. The count starts at zero
and each transition adds one for a live value or zero for a missing
one. Therefore it is between zero and `j` and fits in a byte for
at most 64 frames. The sum starts at positive zero, adding the live
sample or positive zero in that order. After all frames, let `N` be
the resulting count and `S` the sum.

* A successful call requires `N > ddof` in every lane. In particular
  a successful CCDProc output has at least one live value in each
  pixel, so the output mask is entirely false. If any lane fails,
  every temporary plane is discarded. The original functions handle
  empty slices, including the warning order and promoted failures.
* The mean is `S / N`. A second pass sums squared differences from
  that rounded mean, again in frame order. Missing samples contribute
  zero. Population or sample variance divides that sum by `N - ddof`.
  Standard deviation takes its square root. CCDProc uses `ddof=0`.
  The average's uncertainty divides the deviation by `sqrt(N)`.
  The sum's uncertainty multiplies that rounded result by `N`.
  Replacing these two operations with one multiply by `sqrt(N)` could
  change output bits.
* For a median, extract the retained values again into a 64-element
  scratch buffer. The upper central rank is `N // 2`. Partitioning on
  that rank gives the upper value and, for even `N`, the maximum in
  its left partition gives the lower one. For odd `N` both middle
  values are the same. The implementation adds the two values to a
  positive-zero accumulator and divides by two. This reproduces the
  sign of a zero result observed with NumPy's masked median. The
  adapter creates a view on a new owner, matching the short-axis
  `nanmedian` storage in the pinned version.
* CCDProc's mean and sum paths return new `CCDData` objects.
  `StdDevUncertainty` and its parent and unit attachment use the
  reference constructors. The metadata count `NCOMBINE` records
  the input frame count, even when a pixel has fewer surviving samples.

This argument assumes ordinary IEEE binary64 operations without
reassociation, contraction or excess precision. For a nonzero sample
the allowed magnitudes range from 10⁻¹⁰⁰ to 10¹⁰⁰. The
[previous exponent argument](../development242/PROOF.md#numerical-argument)
bounds sums and squared residuals for 64 samples. Substitution of
zeros for excluded inputs preserves the sum bounds. Dividing by
`N - ddof` uses a denominator from 1 to 64. At the upper end a
squared-residual sum bounded by 2⁶⁷⁴ gives a standard deviation bounded
by 2³³⁷ and multiplication by at most 64 stays finite. A nonzero
variance is at least 2⁻⁸⁹² under the same grid argument. Dividing its
square root by at most eight stays normal. Exact zero has a separate
sign obligation. These bounds do not establish a reduction order for
every CPU or NumPy build. We rely on the noncontiguous **reduction axis**
of a C-order cube using sequential sums in the pinned environment.

## Handled behavior and limits

The [local adapter](../../../src/rastropy/_exposure.py) invokes the
existing [clipping implementation](../../../src/rastropy/_sigma_axis.py)
for eligible mean/std calls. Median clipping and other rejected cases
use Astropy. Once that stage has run, a declined summary computes the
three original reductions on the existing clipped data. Clipping does
not run twice. The [scope](../../../src/rastropy/_sigma_scope.py)
temporarily wraps methods on the original classes. Unmodified descriptors
are restored on exit. Replacing a wrapped descriptor externally leaves
the replacement in place and raises at teardown. Previously captured
public functions and pre-existing instances work inside the scope.
Previously captured bound summary methods still use their original
code. Unsupported forms delegate, including off-thread calls, disabled
acceleration, scaling, weights, incompatible arrays and custom
uncertainty functions. No output or mask is reused across invocations.

Observers include exact dtype and shape, bytes, strides and flags,
immediate ownership, source mutation, repeated object use, units,
header and WCS digests, mask and uncertainty planes and parent linkage,
and ordered warning categories and messages. Tests compare exception
types and messages in selected failing cases. The observers do not
include every warning location, Python stack, private descriptor identity,
memory address, intermediate allocation, asynchronous interruption,
foreign write, or all floating-point status flags. Aliasing tests
cover the declared cases only.

## Machine-checked statements

The [Z3 script](proof.py) checks satisfiable premises and an unsatisfiable
negation for each of [19 local statements](raw/proof.json).

| Count | Claim |
|---:|---|
| 7 | Count update, scratch and frame bounds, tile coverage and uniqueness, positive variance divisor, successful output mask |
| 5 | Central indices including five and six retained values |
| 3 | Quiet-NaN and zero bit patterns and mask-or-NaN omission on the admitted encodings |
| 3 | Zero contribution and nonnegative real sums of squares, a real uncertainty-scaling identity |
| 1 | Sign of the sum of two negative zeros with a positive-zero initial value |

These proofs do not establish the compilation of the Rust code, selection
algorithm, actual NumPy loop order, Python fallback, equivalence of all
machine states, or behavior over the entire supported floating-point
domain.

## Empirical checks

* [Astropy tests](../../../tests/test_exposure.py) exercise the original
  class, the local function, shape and size limits, multiple frame
  counts, mutation, thread and context isolation, negative axes, masks,
  cancellation, NaNs, signed zeros, errors and warnings.
  [CCDProc tests](../../../tests/test_ccdproc_exposure.py) cover
  original methods and the file workflow's combination entry point,
  constructor failures, rejected inputs, callbacks, uncertainty
  propagation, mask storage and tiled combinations. The
  [consumer suite](raw/consumer.log) passed all 279.
* The installed [wheel sweep](sweep.py) visits all 960,792 ordered
  stacks of length 2 through 7 from seven symbols. These are −3,
  −0, +0, 1, the next float above 1, a quiet NaN and a masked 7.
  It compares all eight kernel modes on the 960,540 nonempty stacks.
  Batches containing each of the 252 empty sequences must decline for
  both CCDProc modes and the combined summary. Short batches repeat
  only to satisfy the minimum array size. The [observations](raw/sweep.json)
  also cover 129,969 seeded positions at depths 2 through 64 with at
  least two live samples. Digest agreement assumes SHA-256 collision
  resistance. Most bit patterns, missing-data combinations and reduction
  orders remain untested.
* The [upstream runs](raw/upstream.log) had 134 passes and two skipped
  Bottleneck-specific tests per mode. They exercised 83 native CCDProc
  combinations and 21 native global clips. The [observed data gate](raw/gate.jsonl)
  separately confirms the stack and summary paths.
* The [independent oracle](oracle.py) reads the raw primary FITS
  headers and big-endian pixel payload with NumPy, bypassing Astropy,
  CCDProc and Rastropy. The [six-frame integer criterion](../development242/PROOF.md#independent-image-check)
  rejects at most one sample. It checks the floating bounds and all
  exact ties, sums the integer counts after masking, computes standard
  deviation and both uncertainties in frame order, and sorts the
  original integers with sentinel 65,536 for a rejected value to
  obtain the median. The [observations](raw/oracle.json) record zero
  divergent decisions at all three sizes.
* The [stock](raw/reference.jsonl) and [scoped](raw/gate.jsonl)
  processes ran separately. Every timed worker used the same wheel
  environment for all roles, including unmodified controls. The audit
  checks that the stock process did not load Rastropy via the worker's
  runtime assertions. The archived observations require trust in that
  worker and cannot prove its execution independently.
* The [14-image check](calibration.py) additionally uses existing FITS
  acceleration. All three paths gave the same scientific and storage
  observations and serialized hashes. The first attempt at the separate
  check stopped [before candidate execution](raw/calibration-import.log)
  because the diagnostic accessed the lazily imported extension before
  loading it. The corrected driver imports it explicitly. The repeated
  stock record matched the initial one. No timing draw used this driver.

The earlier [intermittent x87 state discrepancy](../development242/PROOF.md#time-series-state)
was absent in the new [full run](raw/complete.log). Its cause remains
unresolved. That guard and its byte comparisons have not changed.
