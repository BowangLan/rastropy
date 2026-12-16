# Exact boundaries in photon selection

In a one-minute exposure, should a window that matches a good-time
interval exactly count? The [application](photons.py) includes ties.
The result depends on which pair of times you compare.

For an event at 504,838,804 mission seconds, one test interval runs
from 504,838,774 to 504,838,834 seconds. The endpoints agree exactly
in mission seconds. On the locked build, converting the event to UTC
and shifting it by 30 seconds either way placed **both** endpoints
about 4.80 picoseconds earlier than converting the interval directly.
The start comparison consequently rejected the event. Astropy and
Rastropy returned identical timestamp components and decisions.

The [synthetic check](boundaries.py) uses the week 448 time reference,
193 disjoint intervals of 59, 60, 61 and 120 seconds and a grid extending
across the 2016 leap second. It repeats each translated endpoint twice
and includes both adjacent binary64 values. Repetitions and coincidences
in exactly one-minute intervals count as separate rows.

| Rows in this fixture | Count |
|---|---:|
| Total | 1,544 |
| At an exact translated endpoint | 772 |
| Accepted in exact mission seconds | 772 |
| Accepted by both UTC implementations | 624 |
| Accepted only in mission seconds | 148 |
| Accepted only by the UTC implementations | 0 |
| Disagreements on adjacent values | 0 |

The [record](boundaries.json) includes hashes of both Julian components,
the mask and inputs. The test checks every byte, array layout, selection
and native dispatch. This fixture deliberately concentrates on ties.
The counts do not estimate a rejection rate in an observed data set.
On the actual week 448 photons, the two masks agreed at every index.

## What the solver checks

The [16 checks](prove.py) use Z3. Each requires a satisfiable premise
and an unsatisfiable negated conclusion. The first nine cover index
bounds, injectivity, row partitioning, degenerate shapes and broadcast
cases for positive dimensions with at most 2²⁶ cells. The next two
use the binary64 mantissa model on [2²⁸, 2²⁹) seconds. Adding or
subtracting 30 seconds changes the mantissa by exactly 30 × 2²⁴
when both endpoints stay inside the binade. The final five establish
membership equivalence in exact arithmetic, including short and exact-fit
intervals, the last possible interval start and the slice selected by
left and right insertion indices. They assume disjoint ordered intervals
and the documented semantics of insertion on a sorted event list.

The formulas are models. They do not prove the compiler, NumPy, the
Rust implementation or the floating-point UTC path. The counterexample
above rules out extending the real-arithmetic result to every comparison
after a clock conversion. See [UTC arithmetic](../../time-offsets.md)
for the conditions on the two-part calculation.

## Reproduce the check

From the repository root with the locked Python 3.12 environment and
the release extension on a supported Linux machine, run

```bash
study=docs/benchmarks/development277
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/boundaries.py" | cmp - docs/benchmarks/development282/boundaries.json
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
```

For selection defined in mission seconds, compare in those units
before converting to UTC for display. To reproduce an existing Astropy
analysis, retain its order of conversion and comparison. The accelerator
preserves the latter behavior.
