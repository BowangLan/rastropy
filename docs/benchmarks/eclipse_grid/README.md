# What does a full eclipse search cost?

For **ZTF J1637+4917** the same 6,535,967-period fit took **172.13 s
with Astropy** and **19.90 s with Rastropy**. Both methods found the
same two maxima. The first falls just outside the agreed tolerance
for the published period. The second falls inside it. This is an
example where matching Astropy perfectly still leaves a scientific
question open.

<picture>
  <source media="(max-width: 640px)" srcset="elapsed-mobile.svg">
  <img src="elapsed.svg" alt="On one logical CPU the observed ZTF search ran 8.66× faster, the short injection 3.37× and the long injection 7.02×. The injections passed the recovery rule. The observed target missed it.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_grid/compare.html)
and open it locally. Select **Tied peak** and switch **Phase view** to
**Eclipse**. The horizontal axis in the left panel measures frequency
steps from the reference. The right panel places observations at their
phase relative to the center of the fitted eclipse. The highlighted
points retain the same membership at both periods.

[All measurements and controls](REPORT.md) · [Protocol](METHOD.md) ·
[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50654135566) ·
[Original inputs and paper](../keller-bls/README.md) ·
[Study of 33 known binaries](../keller_sample/METHOD.md)

## What changed in the code?

The original call evaluates the fast box least squares likelihood
in Astropy. The scope replaces the inner search with
[one Rust worker](../../transit-search.md) and restores the original
binding on exit. Astropy still prepares inputs, builds the result
object and computes the transit mask. Both searches take the same
periods and duration grid. For example, from the project root with
the locked release build installed, run

```python
import numpy as np
import rastropy as rt
from docs.benchmarks.eclipse_grid.worker import prepare

model, t, _, periods, widths, *_ = prepare("short")

def search():
    result = model.power(periods, widths, objective="likelihood", method="fast", oversample=10)
    i = int(np.argmax(result.power))
    mask = model.transit_mask(t, result.period[i], result.duration[i], result.transit_time[i])
    return result.period[i], mask

original = search()
with rt.accelerate_transit_search(workers=1) as calls:
    accelerated = search()
assert original[0] == accelerated[0]
np.testing.assert_array_equal(original[1], accelerated[1])
print(calls.accepted, calls.declined, calls.restored)
```

The [timed worker](worker.py) runs each visit in a fresh process and
checks all arrays. It includes scope entry and exit, the search, peak
selection and mask. It excludes file input, model construction, grid
preparation and validation. The four configurations each have one
warm-up and eight scored visits, on one logical CPU per case. Control
processes repeat each implementation independently. Every control
interval stayed inside 0.95–1.05. Each speedup is a median of paired
ratios, so it can differ from the ratio of the displayed median times.

| Case | Paired speed [95%] | Seconds saved [95%] | Peak MiB, Astropy → Rastropy |
|---|---:|---:|---:|
| J1637+4917 | 8.66× [8.48, 8.72] | 152.15 [150.35, 153.29] | 526.89 → 588.33 |
| Synthetic short | 3.37× [3.34, 3.38] | 5.15 [5.13, 5.19] | 155.15 → 175.34 |
| Synthetic long | 7.02× [6.94, 7.07] | 185.99 [185.61, 188.87] | 530.95 → 591.70 |

Peak memory rose in all three cases. The large grids
return seven independent arrays of 64-bit results in addition to the
trial periods. That accounts for about 351 MiB of result storage
alone for the long injection. Leave room for inputs and workspace
when running several searches concurrently.

## What the score means

- **Agreement.** For each input, all 36 visits agreed byte for byte
  by SHA-256 on the periods, seven result arrays and winning mask.
  No Rust call fell back. The recorded model state, input bytes and
  warnings passed the same checks. This is empirical validation for
  these arrays and builds. It gives no general proof for other grids,
  platforms, compiler settings or near-ties.
- **Recovery.** The first maximum in increasing frequency must be
  within one grid step of the reference. J1637+4917 is 1.2224 steps
  away. The next trial, tied at the same power, is 0.2224 steps away.
  Both contain the same 15 observations. Reporting the second as the
  winner would change the scoring rule. The short and long injections
  are 0.2464 and 0.4917 steps away. Their masks include all 41 and
  all 6 injected points, respectively, with no extra points.
- **Plot reconstruction.** The [fold generator](folds.py) refits 14
  nearby trials in Astropy outside the clock. It verifies the entire
  grid and input digests, peak power, tied indices, selected periods
  and masks against the full searches. The nearby nonwinning powers
  come from this local refit. The vertical scale is relative to the
  maximum. The observed curve uses filter-aligned magnitudes. The
  simulated curves use relative flux.

Each case ran on a different host. The intervals describe repeated
searches on that host. The [512-period comparison](../development355/README.md)
covers a different range and cadence. Neither experiment establishes
the detection efficiency, contamination, or runtime for all of
[Keller et al.](https://arxiv.org/abs/2105.14028)'s targets.
The two injections use the same random draws and an intentionally
large signal. A representative population with null controls is still
needed to assess the effect of relaxing survey selection.

## Verify the records with uv

From the project root after [installation](../../../README.md#install-with-uv),
run the following. The first command needs the measured revision
[5c9ea38](https://github.com/BowangLan/rastropy/commit/5c9ea38c43950aa35258e0805f3d4e0bc662f3b7)
in local Git history. Omit `--git` on a shallow clone to check all
records and regenerate the inputs without auditing the historical tree.

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_grid.verify --git
uv run --locked --no-sync python -m docs.benchmarks.eclipse_grid.charts --check
uv run --locked --no-sync pytest -q tests/test_eclipse_grid.py tests/test_eclipse_results.py
```

These checks do not repeat the full searches. To time all 108 visits,
use the [measurement instructions](METHOD.md#reproduce-with-uv)
at the recorded revision.
