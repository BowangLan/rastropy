# Can the observing times alone rule out a phase detection?

[A check on 2024–25 forecasts](eclipse_update/README.md) ·
[Rotation statistic](eclipse_selection/phases.py) ·
[Independent calculation](phase_coverage.py) ·
[Tests](../../tests/test_phase_coverage.py)

We added this diagnostic after finding that no 2024–25 forecast
passed the rotation test. We knew the results at the original spacing
for 2020–23 too. The threshold, fitted windows, magnitudes and recorded
pass counts stay fixed. This analysis asks a narrower question. For
a given window and set of dates, **could any magnitudes have passed?**

Consider five observations at exactly the same phase inside the window
and five at the opposite phase outside. If the window covers 1% of a
cycle, the same five points will be selected by 1% of all rotations.
Even an arbitrarily deep dip on those dates cannot reach a rotation
fraction of 1/1,980. Uneven spacing can have a similar effect in
measured data.

## The minimum fraction

Take N observed points with reduced time offsets from the predicted
center. Let A be the m points inside the strict window at that
center. The test first requires a positive duration shorter than one
cycle and at least five observations on each side of the comparison.
If these requirements fail, a detection is impossible regardless of
the measured brightness. We leave the minimum fraction blank.

Otherwise define F as the fraction of center positions for which
the selected points are **exactly** A. Every such position gives the
same number of points, the same sum of ranks and the same normalized
score. The test includes ties. Its upper tail must be at least F
whenever the original score is positive. Nonpositive original scores
already fail the test.

### Why the bound is attainable

Assign magnitude 1 to points in A and 0 to all others. Higher
magnitudes mean fainter observations. Twice the tied midrank minus
N+1 now gives the vector `r = N 1_A − m`. For any comparison set B
of size b, the sum of those ranks is

```text
sum_B r = N |A ∩ B| − m b.
```

The rotation statistic divides that sum by `sqrt(b (N−b))`.
Write `u = 1_A − m/N` and `v = 1_B − b/N` for centered indicator
vectors. The score equals `sqrt(m (N−m))` times the normalized
inner product of u and v. Cauchy–Schwarz bounds that product by
one. Equality requires positive proportionality. Both sets and
their complements are nonempty, so positive proportionality requires
identical signs at every observation and therefore B = A.

Thus the ideal signal gives a positive score at A and its tail is
**exactly F**. After the initial coverage checks, passing is possible
if and only if F is at most the specified threshold. Equality is a
pass. This proof applies to the rotation statistic on a fixed list
of phases and fixed membership. It says nothing about the likelihood
of those ideal magnitudes under a physical model.

## Calculation and checks

1. Compute the same binary64 offsets as the original test. Keep a
   point on an edge outside the original window.
2. For each point, form the circular arc of centers within half
   a duration of it. Use that arc for a point in A. Use its complement
   for a point outside A.
3. Convert all offsets, the period and half duration to integers
   with a common power-of-two denominator. Sweep the arc endpoints.
   Sum the lengths of **all** intervals where all N conditions hold.
   Isolated boundary points have zero length. The resulting integer
   length divided by the integer period is F.
4. Verify this fraction against a separate rotation test using the
   ideal magnitudes. Check that every reported positive observed
   score has a tail at least this large and that no actual pass
   violates the bound. Compare integers before formatting for display.

The tests enumerate all 330 multisets of four positions on an
eight-point phase grid for each of three widths. A separate rational
implementation checks every open interval at its midpoint. Other tests
cover neighboring floating-point values, subnormals, repeated phases,
disconnected arcs and exact threshold equality. They can catch mistakes
in the implementations. The derivation above establishes the identity
under the stated assumptions.

The calculation treats the supplied binary64 residues as exact.
Different timing systems, integration times or roundoff in forming
the residues can change membership. The false-alarm interpretation
requires the assumptions in the [study plan](bls_resolution/METHOD.md#outcomes).
An attainable threshold does not imply adequate statistical power.
A failure does not establish the absence of an eclipse.
