# From scalar lists to angle arrays

[Usage and input limits](../../coordinate-batches.md#lists-of-numbers-or-angles) ·
[Python dispatcher](../../../src/rastropy/coordinates/_angle_lists.py) ·
[Rust numeric collector](../../../rust/src/angle_lists.rs) ·
[Quantity collector](../../../rust/src/quantity.rs) ·
[Tests](../../../tests/test_angle_lists.py)

Astropy accepts [sequences of angles](https://docs.astropy.org/en/stable/api/astropy.coordinates.Angle.html),
[coordinate components](https://docs.astropy.org/en/stable/coordinates/skycoord.html)
and [lists of observations in a table](https://docs.astropy.org/en/stable/table/construct_table.html).
The reference for this implementation is the pinned
[Astropy 7.2.4 constructor](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py).
Its list case converts each element to an angle before Quantity stacks them.
One list of ordinary numbers therefore produces many temporary objects.

## Contract

* For a numeric list, Rust checks exact element types under the GIL, rejects
  nonfinite numbers and restricts integers to the exact range. NumPy float32
  stays float32. Other accepted numbers become binary64. A second route
  copies scalar, native, aligned float32 or float64 buffers with matching
  types, shared unit identity and no extra attributes. Longitude scalars
  also need the shared default wrap object. Both routes make independent,
  ordered output. Neither memoizes input objects.
* The Python guard checks the target unit and the restrictions that would
  otherwise affect individual elements. Crossed Latitude and Longitude
  inputs, out-of-range latitudes, noncanonical longitudes, mixed units,
  custom classes, conversion requests and unsupported signatures go through
  the original method. A fallback can raise, warn or even modify a supplied
  object exactly where Astropy does. The collector must leave the list
  untouched before handing it back.
* A qualifying list still runs the genuine constructor on a fresh array.
  The result views the carrier, matching the base chain created by
  stacking. The original outer Latitude and Longitude methods check or
  wrap the whole result. The optional output wrap may differ from 360°.
  QTable retains responsibility for masks, units and column ownership.
* The separate degree-pair route reuses the existing
  [SkyCoord batch builder](../../../src/rastropy/coordinates/_batch.py).
  It only admits pairs accepted by the numeric collector and the
  existing direction and frame checks. The local SkyCoord remains a
  subclass. The scoped original preserves Astropy's class identity.
* In the reference version the angle-unit cache is unbounded. With a
  list of length `n` it receives `k*n + 4` calls. Observed `k` is 3 for
  numbers, 2 for an accepted different scalar class and 1 for the exact
  target class. After the initial argument lookup, the other keys are
  the shared unit. The fast path performs the first lookup, four real
  constructor and view lookups and `k*n - 1` further real cache calls.
  A pair of numeric degree columns needs `6*n + 10` in total including
  two copies. We retain this linear cost to preserve public cache counters.
  The reference call counts are source-derived and empirically checked.

## What is proved

[Sixteen Z3 checks](prove.py) require a satisfiable domain and an
unsatisfiable negation of each claim. For four- and eight-byte elements
these cover in-bounds writes, disjoint ordered slots and the induction
step for copying a prefix. Other checks cover finite binary32 round trips
via binary64 under nearest-even rounding, the existence of a 53-bit
significand for each admitted integer magnitude, latitude rejection and
longitude no-op predicates for both precisions, and four cache count
identities. The wrap claim assumes the same positive endpoint and an
exact zero lower endpoint in the reference comparison. Integer
representability assumes that an exact conversion is correctly rounded.

Run from the checkout with

```sh
PYTHONPATH=. uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development361/prove.py
```

These are lemmas about a model. They do not prove PyO3 extraction,
Rust allocation, NumPy casts, Astropy's call graph or full equivalence.

## Differential evidence

[Dedicated tests](../../../tests/test_angle_lists.py) check raw bytes,
signed zeros, subnormals, dtypes, buffer flags and bases, pickle bytes,
angular conversions, the frame representation cache, QTable parent
links, units, metadata, input isolation and mutation after construction.
They compare warm and cold cache counters, warning categories and
messages, exception classes and text. They also exercise adjacent bounds,
invalid and mixed inputs, foreign callbacks, changed methods, nested and
stale calls, disabled backends, fresh imports in four scope orders and
thread and context ownership. Hypothesis samples additional binary64 lists.

```sh
uv sync --locked --python 3.12 --extra benchmark-data --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync pytest -q tests/test_angle_lists.py tests/test_sky_degree_columns.py tests/test_angle_scope.py tests/test_quantity_collection.py tests/test_table_rows.py
out=$(mktemp -d)
for arm in stock angles sky; do
  PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --locked --no-sync python docs/benchmarks/development361/upstream.py "$arm" "$out/$arm.json" || exit 1
done
cmp "$out/stock.json" "$out/angles.json" && cmp "$out/stock.json" "$out/sky.json"
```

The seven installed Astropy test modules gave identical per-phase outcomes
on CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Each run had 1,153 passes,
4 skips, 4 expected failures and 3 remote cases deselected. None had a
qualifying long list. This checks compatibility of adjacent behavior.
The dedicated tests assert that eligible calls actually take Rust.

## Assumptions and open cases

Use ordinary library bindings and the standard unmodified unit registry
and cache, default NumPy errors, nearest rounding and valid NumPy-owned
or safely borrowed buffers. The class wrapper is visible to introspection.
Do not overlap independent patches, concurrent mutation, registry changes
or async tasks in the same context. Trace hooks, allocation failures,
reference counts, warning locations, traceback frames, floating-point
status flags, alternate NumPy builds and private cache internals beyond
the observed counters remain outside the evidence. No distribution of
user input types or workflow frequencies follows from these tests.
