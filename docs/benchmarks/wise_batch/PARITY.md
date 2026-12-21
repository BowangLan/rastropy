# Which decisions can be batched safely?

[Program](../../../examples/wise_batch.py) · [Original selection](../../../examples/infrared_search.py) ·
[Single-visit priority](../../../examples/wise_followup.py) · [Timing plan](METHOD.md)

The batch example changes post-processing only. Both fit functions
are interchangeable inputs to the same example. The example is
deliberately specific to short WISE visits. It is separate from
Rastropy's public Astropy compatibility layer.

## Input contract

Use the original `Visits` structure with plain native arrays and a
sequence of the corresponding fitted edge pairs. The offset vector
partitions both bands and the time and count columns. A source has
0 to 64 visits and increasing finite times. Use signed 64-bit offsets
and parent IDs. Times and both bands use contiguous rows of binary64
values. Require fluxes and errors in [10⁻¹², 10¹²] in the units of
the exposure reader. These bounds keep differences, squares and
uncertainty ratios well inside the normal range when nonzero.
No masks or missing visits within the arrays are allowed.

A curve with fewer than two visits has no fit. Otherwise each band
has a vector of finite increasing edges from the first through the
last visit. Each block has at least one sample. The routine rejects
misalignment, empty blocks, invalid shapes, unsupported ranges and
absence of a required fit with `ValueError`. It assumes data and
edges from the same fit. It cannot check provenance from coordinates
alone. The example does not emulate arbitrary malformed Python objects.

## Order and decisions

- Each tile contains at most 2,048 entire sources. Subtracting the
  first offset in a tile preserves its integer intervals. The original
  row order and within-source time order are unchanged.
- Bound the binary search for every interior edge by that source's
  offsets. The first sample at or above the edge starts the next
  block. Across sources a one-sample curve occupies an unused run.
  Empty curves add no starts. Every accepted interval therefore has
  exactly the same samples as in the original per-source reduction.
- Sort blocks by integer source position and then by their average
  flux. Stable sorting preserves chronological order for equal means.
  The original rule also uses a stable sort. Visit counts, merged
  values and the order of additions within a running baseline are
  unchanged. A new array owns each resulting high-visit mask.
- With finite nonnegative estimates `a` and `b`,
  `d > 5 × max(a,b)` is equivalent to
  `d > 5 × a and d > 5 × b`. Multiplication by a positive constant
  and rounding to nearest are monotone. Test the noise limit first.
  Compute the scatter only if that test passes or the final baseline
  must be returned. Equality at either limit keeps the block. Both
  versions use `math.fsum` in the same order, the same scalar square
  and `math.hypot`. No rounded total is reused as an input to `fsum`.
- The variability test groups equal-length rows without padding.
  It still tests the two separate sums around each band's median.
  A joint excess with adjacent dates has priority. The original peak
  selector handles every such case. Otherwise visit the isolated
  excesses in increasing order and replace a prior candidate only
  on a strictly larger score. Equal scores select the first date.

## What remains empirical?

The reasoning above establishes the grouping and comparison identities
conditional on equal rounded inputs and ordinary arithmetic. Equality
of binary64 intermediates also needs the installed reduction and
median kernels to perform equivalent operations for these row layouts.
In particular, `np.add.reduceat` must reduce each contiguous run in
the same order. We test these assumptions against the per-source
algorithm on the recorded observations, on randomized short light
curves and at the decision boundaries. These experiments do not
constitute a proof for every NumPy build or floating-point environment.

No change is made to the conversion from magnitude to flux. That
step [can change the final score across CPU models](../wise_platform/README.md).
No cross-CPU bitwise equivalence or equality of sticky arithmetic flags
is asserted. The timed programs must agree on the same host, including
the final decision state. The test cannot establish physical reality
or completeness of the selected flares.
