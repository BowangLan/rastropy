# Iterating over ZTF DR24 sky positions

[Interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development343/compare.html) · [Timings and intervals](REPORT.md) · [Data and protocol](METHOD.md) · [Parity and limits](PROOF.md)

## From Parquet to Galactic coordinates

The complete 899,259-position job took **4.987 s with Astropy** and
**2.026 s with Rastropy**. The median speedup was **2.46×** with a 95%
interval of 2.44–2.59×. Vectorized Astropy took **129.58 ms** by
keeping both columns together. That approach works if the application
can skip making a Python object for every position.

<picture>
  <source media="(max-width: 640px)" srcset="total-mobile.svg">
  <img src="total.svg" alt="The complete ZTF job ran 2.63×, 3.13× and 2.46× as fast as stock Astropy for 16,384, 131,072 and 899,259 positions.">
</picture>

Prior is [1211660](https://github.com/BowangLan/rastropy/tree/1211660ae5a9b72c2dfe53b56945ca916f97b6ab).
It already accelerated the constructor. Both versions use one scope
around the two calls below. Against that version, the new full job
cleared the predeclared 5% threshold for the two smaller inputs. The
largest input was **inconclusive** at 1.048× (1.032–1.069×).

## Where the time goes

```python
from astropy import units as u
import rastropy

points = list(degrees)
original = u.Quantity(points, unit=u.rad)
with rastropy.accelerate_quantities():
    points = list(degrees)
    result = u.Quantity(points, unit=u.rad)
```

The list still costs **1.845 s** on the full file. The new path for
`list(degrees)` alone ran **1.06×** as fast as Astropy (1.03–1.08×).
Rust checks the current unit on demand and asks NumPy for a view.
The result includes every Quantity and its original memory sharing.

<picture>
  <source media="(max-width: 640px)" srcset="iteration-mobile.svg">
  <img src="iteration.svg" alt="List creation ran 1.16×, 1.10× and 1.06× as fast as Astropy for 16,384, 131,072 and 899,259 positions.">
</picture>

Each group has its own time scale. Bars show median times. Ratios
compare the two runs on each host before taking the median across
eight hosts. The array arm has no iteration time because it skips the
operation. For a comparison starting from individual positions see
the [constructor study](../development342/README.md).

## Reproduce

See the [pinned input and run instructions](METHOD.md). Set ZTF_CATALOG
to the local archive. Use the [example](../../../examples/ztf_positions.py)
to compare the ordered output hashes of the three paths. The CLI
scopes the script. The benchmark scopes only the two calls above.
In the locked Python 3.12 environment the scoped script also visited
42 elements outside the list operation. Running the scoped script with
`--array` isolated those extra events. Subtracting the two counts gave
exactly the number of positions at each size.

```sh
uv sync --locked --extra benchmark-data --python 3.12
uv run --no-sync maturin develop --release --locked --skip-install
uv run --no-sync python examples/ztf_positions.py "$ZTF_CATALOG" --rows 899259
uv run --no-sync python -m rastropy --scope quantities --audit examples/ztf_positions.py "$ZTF_CATALOG" --rows 899259
uv run --no-sync python examples/ztf_positions.py "$ZTF_CATALOG" --rows 899259 --array
```

To verify the archived observations and recreate the charts, use a
checkout with both measured commits available.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development343
uv run --no-sync python "$study/verify.py" --git
uv run --no-sync python "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --no-sync python "$study/charts.py" --check
uv run --no-sync python -m pytest tests/test_quantity_iteration.py tests/test_benchmark_charts.py
```
