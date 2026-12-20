# Does rounding trial frequencies change the eclipse?

**Yes for 6 of the 33 stars.** The rounded grid put 35 additional
observations inside the fitted eclipse and dropped 37 others. Both grids
matched the same five published periods out of the 15 in range. Comparing
only the number of recovered periods would miss the change.

<picture>
  <source media="(max-width:640px)" srcset="membership-mobile.svg">
  <img src="membership.svg" alt="Rounding the trial frequencies moved 9 winning indices and changed which observations fell in the eclipse on 6 of the 33 systems. All 33 post-search decisions stayed the same.">
</picture>

[Inspect individual exposures and folded light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_precision/compare.html)
by saving the HTML file and opening it locally.
[All 33 comparisons](REPORT.md) · [72 changed observations](changed.csv) · [Method](METHOD.md)

## What changed between the two runs?

Start with [the same 33 ZTF binaries](../keller_sample/README.md)
from [Keller et al. (2022)](https://arxiv.org/abs/2105.14028).
Use the same 20,879 observations and evaluate every one of the
428,950,215 trial periods. In a second search, store the frequencies
in 32 bits before converting them back to periods.

```python
frequency = 1.0 / periods
rounded_periods = 1.0 / frequency.astype("float32").astype("float64")
```

All light curves, box widths, fits, masks and period comparisons
still use binary64. Keep the original spacing to decide if a peak
is within one frequency step of the reference. The first highest
peak wins even if another tied solution is closer.

**At fixed precision, Astropy and Rastropy agreed.** Within each grid,
the records match across the eight result arrays, the order of all
equal peaks, the winning observations and the post-search decisions.
The [production implementation](../../transit-search.md) uses the
periods the caller supplies. The conversion above belongs only to
this experiment.

## What can go wrong with a count?

* **An index can move without changing the eclipse.** For NZ Boo the
  first maximum moved from 888,818 to 888,817. Both fits still used
  exactly the same 32 observations.
* **An unchanged count can hide a different observation.** For
  J1513+7037 one exposure left the eclipse and another entered it.
* **One step can change several observations.** For J1901+5309 a
  move of one index changed the mask from 44 observations to 39.
  Both windows passed the cuts.
* **Only one band wins.** The short-period masks changed in 22 of
  33 searches. The long-period masks changed in six. Taking the
  better peak across both bands left six changed systems in total.

Rounding did not collapse any adjacent frequencies in this sample.
The largest shifts were 0.099 of a nominal short-band step and 0.495
of a long-band step. A small change to the trial period can move
observations across bin or window boundaries after many cycles.
When the highest peak changes, the difference between winning periods
can exceed the rounding error of an individual trial.

## Scope and limits

This is a CPU sensitivity test motivated by the
[cuvarbase frequency representation](METHOD.md#why-check-this).
A full GPU search can also change time precision, scoring, phase
arithmetic, binning, duration grids and data movement. Its speed
and recovery remain open questions. Both Astropy and Rastropy made
one visit per rounded target. Those visits support the numerical
comparison. Use the [repeated original-grid study](../keller_sample/REPORT.md)
for timing.

The result describes these known binaries. It does not estimate
how often rounding changes discovery or false-alarm rates in a
survey. The unchanged five matches give no guarantee for longer
baselines, sparse sources or other targets. When comparing methods,
check the period, the actual observation IDs, the fitted fields and
the survey decision separately.

## Audit the result

The [method and source](https://github.com/BowangLan/rastropy/tree/fb8df0e4ac831261564821dc6c86dd63435e49f4/docs/benchmarks/bls_precision)
precede the [five hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50680854701).
Each job alternated the first implementation by target index, running
a pair of fresh processes for each target on one logical CPU. The
[verifier](verify.py) checks the records against the SHA-256 values
archived from the job logs, the pinned builds, release settings and
the original measurements.
It refits every reported maximum with stock Astropy and reconstructs
the corresponding masks. A digest check cannot independently find an
unreported maximum. To repeat both searches, use the
[reproduction commands](METHOD.md#reproduce) at the respective commits.

In a [full clone](../../../README.md#install-with-uv) with the locked
Python 3.12 environment, run

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_precision.charts --check --git --grids
uv run --locked --no-sync pytest -q tests/test_bls_precision.py tests/test_bls_precision_results.py
```

The first command also reconstructs both full frequency grids and
input state for every star and checks the committed figures, CSV,
table and standalone HTML. Drop `--git` to omit the historical source
check, or `--grids` to refit just the recorded maxima.
[Photometry, label provenance and data credits](../keller_sample/METHOD.md).
