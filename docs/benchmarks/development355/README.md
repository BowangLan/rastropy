# How much faster is a transit search with Rastropy?

[Measurements](REPORT.md) · [Timing protocol](METHOD.md) ·
[Parity and proof limits](PROOF.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development355/compare.html)

The large field search took **14.48 seconds with Astropy and 137 ms
with Rastropy**. The earlier Rust implementation took 206 ms on the
same host. Each job starts with measured light curves in memory, converts
magnitudes and errors, evaluates all five trial durations and returns
the periodograms, the best transit masks and the fitted models.

## Field 558

Each star has 2,048 trial periods from one to ten days. Durations range
from five to 80 minutes. The 32-star run evaluates 65,536 periods in total.
Its paired speedup was 106.05× with a 95% bootstrap interval of
104.93–106.37×. It is the only size on this grid to clear 100×.

<picture>
  <source media="(max-width: 640px)" srcset="ztf-mobile.svg">
  <img src="ztf.svg" alt="Astropy, prior Rastropy and current Rastropy for ZTF field 558. 1 star 85.88×. 8 stars 93.99×. 32 stars 106.05×.">
</picture>

## Four additional fields

Each candidate has 512 trial periods from one to 40 days. Shortening
the minimum duration to two minutes means testing many more possible
start times per period. Most bins are empty. The original algorithm
still visits them. The prior and current Rust searches skip repeated
windows. The new implementation also orders short sequences in registers
and checks groups of four end positions together.

The 64-candidate run took **21.05 seconds with Astropy and 57 ms with
Rastropy**, a paired 368.92× speedup with a 95% interval of
366.10–372.79×. The new implementation was 1.44× as fast as the prior one.

<picture>
  <source media="(max-width: 640px)" srcset="holdout-mobile.svg">
  <img src="holdout.svg" alt="Astropy, prior Rastropy and current Rastropy for White dwarf candidates. 4 candidates 240.52×. 16 candidates 333.45×. 64 candidates 368.92×.">
</picture>

For both charts, compare bars within a row. Teal shows the prior release
build and red the new build. The [independent checks](PROOF.md) cover
both likelihood and signal-to-noise searches. The timing jobs use
likelihood. Transit candidates require separate scientific validation.

## Compare the same script

Choose [field 558](../../../benchmarks/transit_survey.py) or
[the four-field script](../../../examples/short_transits.py). In this
example `curves` is the selected four-field sample.

```python
from examples.short_transits import read_curves, search
import rastropy

curves = read_curves("selected.npz")
original = search(curves)
with rastropy.accelerate_transit_search(workers=1):
    accelerated = search(curves)
```

The original Astropy call inside both searches is
`model.power(periods, durations, objective="likelihood", method="fast", oversample=10)`.
Astropy still builds the results and evaluates the mask and model.
The [scope documentation](../../transit-search.md) lists input limits
and fallback behavior. The [timing commands](METHOD.md) produce
`selected.npz` in the candidates output directory.

## Verify the published comparison

Run from the repository root after syncing the locked environment.
Use a full checkout for the Git revision check. The negative tests
change individual records to check rejection of shifted schedules,
changed results, invalid builds and missing measurements.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development355
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync pytest -q tests/test_short_transit_windows.py tests/test_transit_charts.py
```
