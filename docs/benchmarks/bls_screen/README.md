# How many eclipse searches fit in 30 CPU minutes?

**Astropy finished four stars. Rastropy finished all 33.** At that
point Astropy had yet to reach the first period match in the fixed
order. After completing all 33 searches, both had the same five
matches and the same missed periods. The [earlier Rust build](https://github.com/BowangLan/rastropy/tree/282d7c7ab518daa4b544e36a3b1893454c7a4a98)
reached 32 stars and all five matches within the half hour.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="On 33 ZTF binaries Astropy used 197.86 CPU minutes, the earlier Rust code 30.31 and Rastropy 19.81. Thirty minutes covered four, 32 and 33 complete searches.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_screen/compare.html)
and open it locally. Set a budget, switch to the independent repeat,
or choose a star to see where the time went. The
[original light curves](../keller_sample/README.md) show which
observations fell inside each eclipse.

[Full results](REPORT.md) · [Each visit](visits.csv) ·
[All eight budgets](budgets.csv) · [Plan](METHOD.md) ·
[Filter argument](PROOF.md) · [198 measured visits](https://github.com/BowangLan/rastropy/actions/runs/50691909323)

## What changes in a script?

Use Astropy to construct the model and the same arrays of periods
and durations for both calls. The [example](../../../examples/keller_population.py)
also applies the same first-peak rule and computes its transit mask.

```python
from pathlib import Path

import numpy as np
import rastropy
from examples.keller_population import prepare, read

# One of the 66 grids, from the repository root
t, flux, _ = read(Path("docs/benchmarks/keller_sample/epochs.csv"), "J1637+4917")
model, periods, durations, _ = prepare(t, flux, "short")

# Original Astropy
reference = model.power(periods, durations, method="fast")

# Same Astropy model with Rastropy enabled
with rastropy.accelerate_transit_search(workers=1) as scope:
    result = model.power(periods, durations, method="fast")

np.testing.assert_array_equal(result.power, reference.power)
print(scope.accepted, scope.declined, scope.restored)
```

For each of these 66 grids the scope reported `1 0 True`. On
eligible dense inputs, the [Rust implementation](../../../rust/src/bls/unit.rs)
computes a conservative upper bound for a window of observations.
If it could still win or tie, the search evaluates the full score
in the original order. This lets it rule out many windows cheaply.
The filter uses 32-bit arithmetic for the bound. The trial periods
keep their supplied precision. [Rounding the frequencies instead](../bls_precision/README.md)
changed the winning exposure IDs on six stars.

## Same data, three implementations

Every pass read local ZTF photometry and searched **428,950,215
periods** in total. This includes both period ranges for every known
system, even those that failed the initial variability cuts. For each
star one Linux x86-64 runner measured all three implementations and
their independent repeats. Each process had one logical CPU.

| Implementation | CPU minutes | Repeat | Peak memory | Complete stars in 20 min | Period matches in 20 min |
|---|---:|---:|---:|---:|---:|
| Astropy 7.2.4 | 197.86 | 198.39 | 893 MiB | 3 | 0 |
| Earlier Rust `282d7c7` | 30.31 | 30.25 | 985 MiB | 21 | 3 |
| Rastropy `c5ed434` | 19.81 | 19.95 | 985 MiB | 33 | 5 |

The complete job was **9.99× faster** than Astropy (95% interval
9.65–10.36) and **1.53× faster** than the earlier Rust build
(1.50–1.56). The first comparison saved 178.05 CPU minutes. Of the
10.50 minutes saved over the earlier Rust search, 9.89 were in the
long-period searches. Peak memory rose by about 92 MiB over Astropy.
It includes the extra verification, which the work clocks exclude.

The tables sum the times for individual targets across five runners.
The budget simulation uses the same fixed order, stopping before
the first star that cannot finish. The repeat reached the same stars
and matches at all eight budgets. The paired intervals resample stars
within runners. A different computer, cadence, period range or target
order can give different costs and counts. The [first study](../keller_sample/REPORT.md)
used other hosts. Compare implementations within each study.

## What still needs evidence?

- **Scientific recovery.** In [Keller et al.](https://arxiv.org/abs/2105.14028)
  Table 1, 15 published periods fall inside the two ranges. The first
  maximum agreed within one frequency step on five. Another four had
  an equally strong matching maximum. We retained the first-maximum
  rule throughout. One of the five, J1724+6044, would fail the initial
  screen. The [Gaia experiment](../eclipse_selection/METHOD.md) tests
  the effect of those cuts using added signals.
- **Compatibility.** The [proof](PROOF.md) gives a sufficient condition
  to skip windows relative to the scalar score under stated arithmetic
  assumptions. The [tests](../../../tests/test_transit_unit_screen.py)
  exercise both the filter and delegation. For this sample every visit
  matched the original recorded input and model state, period and fit
  arrays, layouts, first peak, tied masks and selection results.
  This is empirical evidence for those inputs. Cross-platform arithmetic,
  unseen inputs and completeness of the astrophysical model remain
  separate questions.
- **Survey cost.** The [timing protocol](METHOD.md) includes input,
  grid construction, public search, selected mask and candidate
  extraction. It excludes acquisition, startup, evaluating published
  labels and follow-up. Known binaries cannot estimate the discovery
  rate among unclassified targets.

## Verify without repeating the searches

Use a full Git checkout and the [uv environment](../../../README.md#install-with-uv).
The first command checks the archived jobs against both source trees,
reconstructs the grids and regenerates the chart and tables in memory.

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_screen.charts --git --grids --check
uv run --locked --no-sync pytest --portable -q tests/test_bls_screen_results.py
```

For a new measurement see the [frozen plan](METHOD.md) and
[data sources and credit](../keller_sample/README.md).
