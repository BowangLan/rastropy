# From a continuous start date to a finite set of injections

[Design](METHOD.md) · [Implementation](windows.py) ·
[Exhaustive small cases](../../../tests/test_infrared_calendar.py)

## Claim

Fix strictly increasing dates `t[0:n]`, a positive duration `D` and
a continuous uniform start `s` on a nonempty bounded interval. If the
only effect of the pulse is a fixed per-band addition at visits with
`s ≤ t[i] < s + D`, then weighting one evaluation per distinct set of
visits by its start-interval length gives exactly the same recovery
probability as integrating that rule over every start. The empty set
and the other ineligible sets contribute zero under our scoring rule.

## Derivation

Each visit is bright precisely when `t[i] − D < s ≤ t[i]`. Thus its
indicator changes only at two coordinates. After clipping those
coordinates to the survey, the complete vector of indicators is
constant on each interval open on the left and closed on the right.
At a simultaneous entry and exit the right endpoint still belongs
to the interval immediately to its left. Testing this endpoint
keeps the strict upper bound in the original pulse definition.
The choice of inclusion at the two survey limits changes zero measure.

For a selected interval ending at `y`, binary searches for the first
time at least `y` and at least `y + D` return a slice `[a,b)`. Since
dates increase, this slice contains all the bright visits. Every
nonempty slice can also be constructed without an event sweep.
With start limits `L,H`, its length is

```text
left  = max(L, t[b−1] − D, t[a−1] if a > 0)
right = min(H, t[a],       t[b] − D if b < n)
length = max(0, right − left)
```

The middle terms include the last and first selected visits. The
other two constraints exclude their immediate neighbors. Monotonicity
then excludes all further visits. These nonempty cells are disjoint
up to boundaries. Subtract their total length from `H − L` for the
possibly disconnected set of starts with no visit.

For a given source and amplitude the injected values, dates and
uncertainties depend only on the slice. The detector does not receive
the generating date or duration. Its deterministic result can
therefore be reused across identical slices even when the durations
differ. Each duration still has its own length and denominator.
Pooling time across objects at one duration gives equal weight per
object because each has the same start interval.

## Representation and limits

On the date range [32,768, 65,536) a binary64 value is an integer
multiple of 2⁻³⁷ day. Multiplying by 2³⁷ changes only the exponent
and gives an exactly representable integer. Convert to Python integers
before subtracting or adding days. Store lengths in signed 64-bit
arrays. Per duration the largest total is bounded by
`582 × 4745 × 2³⁷ < 2⁵⁹` ticks, including a bootstrap draw with 582
copies of one source. Do not sum all durations into a single counter.
Ratios, medians and bootstrap quantiles use floating-point arithmetic.

The argument proves the integration identity given these assumptions.
The endpoint sweep, slice intersections and direct enumeration of
integer ticks are independently tested on all subsets of eight dates
under ten durations and five windows. That check is finite. The
empirical comparison with Astropy addresses the detector itself.
Neither the proof nor the tests model a continuous flux profile,
uncertainty in the dates, or missing low-signal exposures.
