# Reading a near miss

[Scoring rules fixed before the runs](METHOD.md) · [Implementation](scoring.py)

We added these **exploratory diagnostics** after inspecting the first
seven completed records (indices 1, 6, 11, 16, 21, 26 and 31). They
never change the first peak, selection flags, label or the one-step
acceptance test. No search is repeated. The diagnostics describe
differences between frequencies and the finite precision of the labels.

## Why preserve both the first peak and the ties?

Several periods can place the same observations inside the eclipse.
The search returns the first maximum, and that first index can be
farther from the printed period than another maximum with exactly
the same power. The report gives the closest tied solution separately.
Identical power does not guarantee an identical mask. The stored
digests allow this to be checked.

## How far did the predicted eclipse move?

Write `P` for the first best period in days, `D` for its fitted
duration in days, `T` for the observed baseline, `L` for a fixed
reference period, and `k` for 1, 2 or 4. For that fixed multiple the
absolute difference of frequencies in cycles per day is

```text
delta = abs(1/P - k/L)
drift in cycles = T * delta
drift in fitted eclipse durations = T * delta / (D/P)
```

This is the accumulated phase difference, before reducing modulo a
cycle, between two constant frequency predictions that start at the
same phase. A value of two means that they separate by twice the
fitted eclipse width over this interval. The calculation ignores
measurement uncertainty and period evolution. A duration fitted to a
wrong peak can be a poor proxy for the width of the true eclipse. We
report the continuous number, with no extra pass criterion.

The search compares to frequencies of `k/L` because
[Keller et al., §3.1](https://arxiv.org/pdf/2105.14028#page=3)
inspected multiples of the best period visually. The three Table 1
periods longer than 0.1 days can only appear in the tested range
through a shorter signal. In each diagnostic, state which multiple
was used. Label-based multiples are unavailable to the blind search.

## How much precision is printed?

For a decimal label ending in units of `u` days, assume rounding to
nearest within half that last unit. For a period in seconds, divide
both the printed number and its last unit by 86,400. Use both endpoints
of this closed interval, allowing either rounding convention at an
exact tie. For any positive period in that interval the corresponding
frequency in the search lies in

```text
[k/(L+u/2), k/(L-u/2)].
```

Compare the distance from `1/P` to this interval with a single step
of the winning grid. Use rational arithmetic for the decimal ranges
and the exact binary64 values of `P` and the frequency step. This
answers only whether rounding **could** account for the difference.
There is no assumption of a uniform error distribution. The labels
may be truncated, represent a different feature, or differ physically
from the apparent period at the observation epochs.

For example, [Keller Table A3](https://arxiv.org/pdf/2105.14028#page=18)
lists 0.02834 d for WZ Sge. The [NASA source
summary](https://asd.gsfc.nasa.gov/Koji.Mukai/iphome/systems/wzsge.html)
lists an orbital period of 0.056688 d, roughly twice as long. A match
to the printed column is a different test from establishing an orbital
period. We keep the printed label. See also
[Burdge et al., Table 3](https://arxiv.org/pdf/2009.02567#page=11)
for the separate higher-precision comparison for nine other systems.
