# Which eclipse fits have to be repeated?

[Experiment](METHOD.md) · [Runnable grouped search](../../../examples/short_eclipse_search.py) ·
[Boundary and parity tests](../../../tests/test_short_eclipse_search.py)

## Supported inputs and assumptions

The calculation uses the two [existing period grids](../../../benchmarks/keller_bls.py),
positive nonincreasing periods `p`, increasing positive trial durations
`w`, relative times in days, finite plain binary64 arrays and Astropy's
[fast BLS](https://docs.astropy.org/en/stable/api/astropy.timeseries.BoxLeastSquares.html).
Every period can fit the shortest duration. Use either objective,
unchanged weights and oversampling 10. The argument assumes a fixed
floating-point environment with the original per-trial operation order,
no overflow and identical finite objective values for the same boxes.
A no-fit position has power minus infinity. Omit its undefined fields.

## Partition the grid exactly

The [Astropy 7.2.4 fast implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c#L74-L84)
sets `step = min(w) / 10`. It
[tests each duration in whole bins](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c#L160-L200).
For a positive binary64 quotient `q = w[i] / step`, let
`n = trunc(q) + int(q - trunc(q) >= 0.5)`. This matches C rounding
at half-bin ties. Test the stored product `n * step <= 0.5 * p`.
Testing the requested duration can move a trial across the boundary.

1. These fitted widths are nondecreasing, so the retained choices are
   always a prefix. The prefix is nonempty and has the original minimum
   width. A restricted call therefore uses precisely the same bin size.
2. For a fitted width `d`, all periods at least `2 * d` qualify, including
   equality. Multiplication or division by two is exact here. In a
   descending grid these are the initial entries. A left binary search
   in the reversed grid gives the number of excluded entries. Subtract
   that number from the length for the exclusive end of the prefix.
3. Traversing these ends from the largest width to the smallest yields
   disjoint contiguous runs. A repeated end adds no periods. The last
   end is the grid length. Within each run, every period gets the same
   prefix. All periods keep their original order. Return the earliest
   largest score across runs and then across bands.

## Why an earlier maximum can certify the answer

For a fixed period, phase-bin accumulation in the pinned implementation
depends on that period, the common step, the observations and the
oversampling. The maximum period of a batch sizes the scratch buffer.
It does not enter the per-period bin arithmetic. A prefix changes
neither the phase starts nor the traversal order for any retained
duration. The existing maximum changes only on **strict** improvement.

Call the original maximum score at period `i` `U[i]` and the restricted
score `R[i]`. Every allowed model already participated, so `R[i] <= U[i]`.
If the original winner is allowed, it remains the first maximum with
identical parameters. If the winner is too wide, every allowed box was
tested first. A tie among them at the original score would have prevented
that forbidden winner. Thus `R[i] < U[i]` for such a finite winner.
Where no box fit before, none can fit after removing boxes.

Consequences for the first maximum, in original order:

* If the first global maximum is allowed, it survives with the same
  parameters, membership and first index. Post-search vetoes still apply.
* Otherwise, take the best score `L` among allowed original winners,
  or minus infinity if there is none. The final score is at least `L`.
  Omit any period with `U[i] < L`. Refit the too-wide winners with
  `U[i] >= L` using their allowed prefix. Equality may also be excluded
  by strict improvement, but keeping it is conservative. Compare these
  scores and the unchanged legal winners in the original order. Do not
  use the first index in a reordered batch to resolve a global tie.
* This proves the selection rule under the assumptions. It does not
  reconstruct the omitted low-scoring boxes. A certificate of the highest
  score cannot attest to every element of a periodogram.

## Empirical obligations and gaps

Check the boundaries on both sides by one representable period, including
duplicate cutoffs. The tests compare grouped results with separate
Astropy calls per trial and enumerate all 256 binary patterns at eight
dates for two scores. Check the input state, native dispatch, original
period order, outputs and geometric masks on measured grids. The proofs
do not establish equivalence of the Rust kernels on arbitrary inputs.
They rely on the pinned source and consistent floating-point arithmetic.
The recorded byte checks assume no digest collisions. A switch of CPU or
compiler can [alter a center or membership](../doctor_check/PHASE.md).
Reject unmatched references. The argument does not cover an alternative
bin convention, `method="slow"`, changing the shortest width or removing
the earliest tied maximum on an unrelated criterion.

**Selection implication.** A first winner that already passed the old
post-search tests cannot become a missed candidate under this rule.
A change can still remove a raw period match before cuts. It can also
create false leads. Recovery and the review count must be shown together.
