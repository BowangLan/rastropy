# How much do missing errors change detector calibration?

[Measurements and confidence intervals](REPORT.md) · [Protocol](METHOD.md) ·
[Parity and limits](PROOF.md) · [Astropy example](../../ccdproc-spatial.md#propagating-independent-errors)

The complete CCDProc guide took **90.26 ms with stock Astropy and
24.36 ms with Rastropy**. The median paired ratio was 3.71× in 32
rounds on one CPU. The previous Rastropy build took 24.66 ms. The
incremental change of 1.013× fell below the 5% threshold. Only the
complete guide contributes to the [ten projects](../../workflow-timings.md).

<picture>
  <source media="(max-width: 640px)" srcset="ccd-mobile.svg">
  <img src="ccd.svg" alt="Paired speedups over Astropy. CCDProc guide 3.71×. Gain correction 1.16×, 1.30× and 1.18×. Background subtraction 0.96×, 1.55× and 1.42× across the three sizes.">
</picture>

The image rows measure separate Astropy calls on one Palomar exposure
at three sizes. Compare bars within a row. Gain correction improved at
all sizes. Background subtraction on the smallest cut took **1.029 ms
versus 0.987 ms** for stock. This slowdown fell inside the 5% threshold.
The largest cut contains 8,586,240 pixels including 141,300 missing
errors. These calls include the cost of opening and closing the scope.

## What changed in Rust

After overscan correction, some detector counts are negative. CCDProc
leaves missing standard deviations at those positions. In the earlier
build, one such value sent all uncertainty arithmetic for that call
back to Astropy. With only the left input carrying errors, the new
kernel recognizes the exact missing value and preserves it. The guide
went from five of eight uncertainty operations in Rust to all eight.
Astropy still owns the image arithmetic, units and result objects.

```python
import rastropy

# source is an astropy.nddata.CCDData with a StdDevUncertainty plane.
# model is a fixed CCDData background image without uncertainties.
original = source.subtract(model)
with rastropy.accelerate_uncertainties() as scope:
    accelerated = source.subtract(model)
print(scope.accepted, scope.declined)
```

## Verify the comparison

The [four public jobs](https://github.com/BowangLan/rastropy/actions/runs/50207128598)
used revision [71f8cc0](https://github.com/BowangLan/rastropy/commit/71f8cc06c238b16734caa41d70935e3d0f72899c).
The [checksums](pins.json) cover the decompressed JSON records from
each job. The verifier checks 1,460 calls including warmups, compares
the observations and rejects 40 deliberately altered records. All four
stock repeat intervals met the stability requirement for every case.

In separate local processes, all 1,045 installed Astropy and CCDProc
test cases passed with matching warnings and outcome hashes.
Compare [stock](stock.json) and [scoped](scoped.json) from the
[upstream runner](../development284/upstream.py). Of the calls reaching
the uncertainty hooks, 23 ran in Rust and 485 delegated to Astropy.
The new [differential tests](../../../tests/test_uncertainties.py)
exercise the missing marker directly.

From the repository root with a full clone and locked environment, run

```sh
study=docs/benchmarks/development313
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

Omit `--git` in a shallow clone. For a new measurement use the
[protocol](METHOD.md) and pass the resulting records directory to
`verify.py --records` and `analysis.py --records`.
