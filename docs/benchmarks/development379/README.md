# When should I accelerate Quantity?

Already have one numeric column and one unit? Pass them to
`u.Quantity(values, u.deg)` once. That took **0.498 ms** for
546,856 angles in Astropy. Enabling the scalar option added overhead
to this array input.

If your code needs 4,096 separate quantities **and** an array made
from them, creating and collecting the objects took **12.13 ms with
Astropy, 6.15 ms with the default scope and 4.67 ms with the scalar
option**. Starting with existing objects instead gives the much
larger 19.40× collection result. The chart below keeps those costs
separate.

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development379/compare.html)
to switch between all three pairs, see the matching code and display
repeat times. [Full table](REPORT.md) · [How we chose and measured these calls](METHOD.md) ·
[What the tests and proofs cover](PROOF.md) · [Usage notes](../../quantity-collection.md#creating-individual-measurements)

<picture>
  <source media="(max-width: 640px)" srcset="elapsed-mobile.svg">
  <img src="elapsed.svg" alt="Astropy and Rastropy with scalars=True. Five faster, three slower, one inconclusive and four withheld. Creating and collecting 4,096 angles was 2.60× faster. The one-call vector example was slower.">
</picture>

Bars start at zero and use a separate linear scale for each pair.
A dash means repeat measurements varied too much. The first row,
4,096 Python floats, is the primary case. **No reliable speedup on
this case**. The stock median was 4.60 ms and the scalar option took
4.32 ms, but both repeat checks failed. That result leaves the
[earlier default-scope measurement](../development378/README.md)
unchanged.

## The same expressions before and after

```python
import numpy as np
from astropy import units as u
import rastropy as rt

values = np.linspace(0, 360, 4096, endpoint=False).tolist()

def make_series():
    points = [u.Quantity(v, u.deg) for v in values]
    return u.Quantity(points, u.deg)

original = make_series()
with rt.accelerate_quantities():
    default = make_series()
with rt.capture_dispatch() as calls, rt.accelerate_quantities(scalars=True):
    individual = make_series()

for result in (default, individual):
    assert result.unit is original.unit
    assert result.dtype == original.dtype
    assert result.value.tobytes() == original.value.tobytes()
print(calls)
```

This standalone example uses generated angles. The [timed functions](../../../examples/quantity_scalars.py)
use SDSS measurements. The default scope leaves individual numbers to
Astropy. Both scopes pack the list using the same collector. Only
`scalars=True` enables the extra [Rust constructor](../../../rust/src/quantity_scalar.rs).
It is optional for a reason. The 38 public expressions took 0.545 ms
with Astropy and 0.637 ms with the option. Running that sequence 108
times yielded no conclusive improvement. These measurements cover
constructor costs and say little about overall application performance.

## Audit the comparison

The interactive examples assume the measured repository on
`PYTHONPATH` and the SDSS file in the current directory. See the
[download instructions](METHOD.md#reproduce). To check all records
without downloading SDSS, use a checkout with full Git history.

```sh
uv sync --locked --python 3.12
study=docs/benchmarks/development379
uv run --locked --no-sync python -m docs.benchmarks.development379.verify --git
uv run --locked --no-sync python -m docs.benchmarks.development379.analysis | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -m docs.benchmarks.development379.charts --check
node scripts/check_method_comparison.mjs "$study"
```

This checks 3,744 timed visits, 78 warm-ups and 1,742 deliberate
changes to the records, plus the plots. The measured commit is
[9bd88c8](https://github.com/BowangLan/rastropy/tree/9bd88c8d055bc0ef8c351b8ce9bf310949735225).
None of these cases changes the count of accelerated project workflows.
