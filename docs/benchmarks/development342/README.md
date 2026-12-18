# Collecting sky positions from ZTF DR24

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development342/compare.html) · [Raw timing analysis](REPORT.md) · [Protocol](METHOD.md) · [Parity and limits](PROOF.md)

## When the positions are individual measurements

Each object contributes a pair of sky coordinates in degrees. Converting
899,259 of those Quantities to a single array in radians took **3,020 ms
with Astropy** and **45.66 ms with Rastropy**. The median paired speedup
was **69.15×** (95% interval 57.22–74.14×).

<picture>
  <source media="(max-width: 640px)" srcset="collect-mobile.svg">
  <img src="collect.svg" alt="Collecting 16,384, 131,072 and 899,259 paired positions. Rastropy versus Astropy ran 40.21×, 62.47× and 69.15× as fast respectively.">
</picture>

```python
from astropy import units as u
import rastropy

original = u.Quantity(points, unit=u.rad)
with rastropy.accelerate_quantities():
    result = u.Quantity(points, unit=u.rad)
```

**Astropy** checks the full list in Python, stacks the measurements
and converts the stack. **Prior** is [the earlier version](https://github.com/BowangLan/rastropy/tree/8fd4ce2fba2eae8a90cf8d4f220a3f8385196bdc).
It already accelerates stacking but still makes the Python pass when
the output unit is supplied. **Rastropy** checks and gathers in
[one Rust pass](../../../rust/src/quantity.rs). Astropy still performs
the final conversion. The new path was 2.17× as fast as Prior for the
largest collection.

**Array** starts with a single degree Quantity. When the data already
form a numeric array, use `u.Quantity(data, u.deg).to(u.rad)` directly.
The timed conversion on that prepared Quantity took **0.660 ms** for
the largest batch. A dot marks a bar too short to see at this scale.

## From Parquet to Galactic coordinates

Reading the local catalog, preparing the objects, collecting radians
and transforming to Galactic coordinates took **5.107 s with stock
Astropy** and **2.134 s with Rastropy**. The median paired speedup was
**2.37×** (95% interval 2.35–2.42×). These totals already include
the constructor above.

<picture>
  <source media="(max-width: 640px)" srcset="total-mobile.svg">
  <img src="total.svg" alt="The full catalog at the same three sizes ran 2.36×, 2.83× and 2.37× as fast as the object-based Astropy pipeline.">
</picture>

The largest Rastropy run spent 1.988 s on preparation, mostly building
the list. Across hosts the full pipeline gained 1.016× over the previous
version (0.997–1.033×), an inconclusive change. The array path skipped
that list and took **133.56 ms** from the same file. If you control the
input, keeping the two columns together is the fastest measured option.

The bars are median times. Speedups compare the two object-based paths
on each of eight hosts before taking the median. This accounts for small
differences from dividing the displayed times. Each row has its own scale.
The input sizes are nested prefixes of the same observed catalog.

## Reproduce

Start with the [catalog and uv setup](METHOD.md). The [example](../../../examples/ztf_positions.py)
prints hashes of the radians and both Galactic coordinate columns. From
the repository root with ZTF_CATALOG pointing to the verified shard, run

```sh
uv run --locked --extra benchmark-data python examples/ztf_positions.py "$ZTF_CATALOG"
uv run --locked --extra benchmark-data python -m rastropy --scope quantities --audit examples/ztf_positions.py "$ZTF_CATALOG"
uv run --locked --extra benchmark-data python examples/ztf_positions.py "$ZTF_CATALOG" --array
```

Use `--rows 899259` for the full file. The measurement driver times the
scope only around the collection call. The command-line example scopes
the script and checks dispatch.

To check the archived results from a release build with the locked
benchmark dependencies, use the following commands. The source check
with `--git` needs the current and previous measurement commits in history.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development342
uv run --locked --extra benchmark-data python -B "$study/verify.py" --git
uv run --no-sync python -B "$study/reference.py" "$ZTF_CATALOG" | cmp - "$study/reference.json"
uv run --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --no-sync python -B "$study/charts.py" --check
out=$(mktemp -d)
for mode in stock scoped; do
  uv run --no-sync python -B "$study/upstream.py" "$mode" "$out/$mode.json"
done
uv run --no-sync python -B "$study/upstream.py" compare "$out"
```

The upstream comparison checks matching outcomes within the same
environment. Test node IDs can contain paths specific to the installation.
