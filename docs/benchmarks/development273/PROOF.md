# Parity of scatter estimates on masked visits

## What is being compared

An original Astropy table is grouped by a source key. The public
`groups.aggregate(fn)` operation is the reference. For a single column,
the reference is `column.groups.aggregate(fn)`. The scoped versions use
`accelerate_tables(aggregate=True)` and `accelerate_tables(columns=True)`,
respectively. The local Table facade also supports the table expression.
The [Python adapter](../../../src/rastropy/table/grouped.py) chooses
each eligible payload independently. Astropy still handles key copying,
column construction, metadata transfer and assembly of mixed tables.

The seven callbacks are `np.std`, `np.var`, `np.ma.std`, `np.ma.var`,
`median_absolute_deviation`, `mad_std` and `sigma_clipped_stats`.
Only the defaults are intended. For instance, a partial function setting
`ddof=1` follows Astropy. A separate call to `np.median` can emit a
partition warning on masked data. It is never replaced by `np.ma.median`.

The [domain guide](../../grouped-statistics.md#missing-visits) specifies
partition, storage, dtype, version, environment and magnitude predicates.
Assume an unmodified Astropy 7.2.4 and NumPy 2.5.5, ordinary rounding and
NumPy error handling, an 8,192 element buffer, the supported Linux x86-64
floating-point mode and no concurrent modification. Clipping additionally
requires NumPy's own NaN statistics. The mask must be a soft, plain
boolean vector belonging to an ordinary MaskedColumn. Every original group
has between 1 and 4,096 visits and at least one usable visit. The group
count must be at least 128. Bounds are checked on each call. No result
cache can hide a later mutation.

## Conditional equivalence arguments

### Membership and storage

Take boundaries `0 = b[0] < ... < b[k] = len(values)`. The half-open
intervals partition the rows. In the scatter kernel the last boundary
is implicit in the copied data length. Thus no visit can cross an
object boundary. When compacting, after reading position `j` the
written prefix holds exactly the valid subsequence through `j`. The
next append index is at most the next read index. This proves stable
membership by induction and rules out overwriting unread elements.
The scatter kernel works on owned snapshots. Clipping reads the
original spans under a borrow and writes retained values into scratch.

### Population variance and standard deviation

In [the Rust implementation](../../../rust/src/nan_segmented/masked.rs),
the count `m` is the number of visible visits. The sum input retains its
original length, replacing hidden positions with positive zeros. Sum in
the input precision, then divide by `m` in binary64. Form the squared
residuals of visible visits in binary64. Leave positive zeros at hidden
positions in this **second** tree too. Divide its sum by `m` for the
variance and take a square root for standard deviation. A masked float32
series produces float64 scatter even with no missing visits when its
physical mask is an all-false array.

Assume that NumPy uses the same reduction tree, leaf order, precision
and rounding for every corresponding operation. Starting with equal
leaf bits, induction on additions gives equal root bits. Applying the
same division and rounding gives the same residuals and the argument
applies again. The final square root also requires equal rounding.
This establishes the consequence of those hypotheses. A version check
alone cannot prove them for arbitrary builds of NumPy.

For `[3, -6, 1, 4, 8, 3, -2, 0]` with the first two values hidden,
a sequential sum of the six squared residuals gives variance
`10.222222222222221`. The reference returns `10.222222222222223`.
The original mask positions matter even though the two formulas are
identical in real arithmetic.

### Median absolute deviation

The two medians depend on the valid multiset. Permuting its elements to
select the central order statistics leaves the multiset of absolute
deviations about that center unchanged. The even case needs both middle
values. Compute their sum and division in the input precision. Repeat for
the deviations, retaining NumPy's zero convention. A float32 result can
pass through a binary64 buffer and back exactly. The adapter performs
the `mad_std` multiplication by the Python scalar `1.482602218505602` in
NumPy after the cast. Equality of the two rounded centers, signed zero
handling and the final scaling operation remain numerical obligations.

Floating FITS nulls motivate a second tested build after the timed one.
The reader can preserve a quiet NaN behind a true mask bit. It contributes
a zero in either sum tree and is absent from the two median populations.
A quiet NaN propagates silently if NumPy computes a hidden subtraction or
square before restoring the mask. Rust checks the bits before arithmetic.
A signaling NaN, infinity or out-of-range magnitude behind the mask
delegates scatter to Astropy. Visible NaNs always delegate these seven
callbacks. The specific clipping rule below differs for hidden values.

### Default clipping

[The clipping loop](../../../rust/src/grouped_clip.rs) drops masked
visits before testing for finite values, as in the no-axis Astropy path.
It preserves visit order and accepts hidden infinities and NaNs.
Integer inputs through 32 bits widen exactly to binary64. Float32
arithmetic keeps the reference's float32 rounding points.

Given equal initial ordered populations and equal rounded median and
population standard deviation, the inclusive lower and upper bounds
select the same ordered subsequence. Induct through at most five passes.
No rejection terminates the loop. A rejection in pass five requires
recomputing the three final statistics on the survivors without a sixth
rejection. This proves control-flow equivalence conditional on numerical
agreement. A one-bit change at a threshold could change the population
and invalidate the induction. Padding groups and clipping by row can
change the reduction order.

## Failure and state obligations

A decline in any group discards tentative results for its entire column.
The original callback runs on that column in the usual order. This
matters when one late group is entirely masked. Astropy can change a
dtype, store a hidden NaN, emit a conversion warning, omit a column or
wrap a warning promoted to an exception. Fabricating a masked scalar at
the end would miss these effects. The public result has a NumPy-owned
buffer, including for direct column aggregation. Returning a view on a
Rust capsule instead would expose different ownership along its base chain.

## Evidence and limits

* [Python differentials](../../../tests/test_grouped_masked_scatter.py)
  cover all 624 four-slot words over negative zero, positive zero, −3,
  5 and a hidden 99 with at least one visible value. Each of the seven
  callbacks sees every word. For one eight-visit series, both precisions
  are compared to Astropy across all 255 nonempty masks.
* [Rust tests](../../../rust/src/nan_segmented/masked.rs) enumerate the
  eight-slot masks, including empty populations, against separate
  arithmetic and sorting constructions. The Python clipping test
  compares the bounds and survivor counts on a cascade that rejects on
  each pass. The counts are 69, 68, 67, 66 and 65.
* The Python checks compare value and mask bytes, array storage, metadata,
  fill value, pickles, independent edits, method restoration, warning
  category and text, exception type and cause. They include read-only,
  opposite-endian, 4,096- and 4,097-visit inputs, a real in-memory FITS
  round trip, integer clipping, partial callbacks and changed masks.
  [Pipeline tests](../../../tests/test_masked_visit_benchmark.py) also
  check eligibility at 20 valid visits, the cut, visible units and the
  rejection of altered measurement records.
* The [measurement procedure](METHOD.md) compares digests at several
  stages within each size. A digest comparison assumes collision
  resistance. Repeated runs on overlapping prefixes provide no
  independent estimate of the abundance of these patterns on the sky.
  A matching hash cannot establish properties omitted by the serializer.
* These finite checks cannot prove equivalence over all array sizes,
  floating bit patterns, optional reducers, runtime builds or CPU modes.
  The claim excludes custom object side effects, concurrent updates,
  low-memory exits, signal handling, tracing, timing, exact traceback and
  warning locations, and sticky floating-point flags. Temporary method
  replacement is observable during a scope. See the
  [scope limitations](../../accelerate-tables.md).
