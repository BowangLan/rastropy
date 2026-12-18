# Astropy CCDData and Rastropy on Palomar images

[All timings and intervals](REPORT.md) · [Methods](METHOD.md) ·
[Parity and limits](PROOF.md) · [Public measurements](https://github.com/BowangLan/rastropy/actions/runs/50271193618)

The complete CCDProc reduction guide ran **7.34× as fast as stock**
(95% interval 7.32–7.35×). On the same host it took **90.14 ms with
stock packages**, **13.01 ms with the previous scopes** and **12.29 ms
with CCD arithmetic enabled**. The incremental gain was 1.06×. This is
one result in the [ten-project comparison](../../workflow-timings.md).

## Which scope should I use?

Both guide runs with Rastropy use `accelerate_ccdproc()`. The CCDData
measurements below use only the error propagation scope. Start with a
CCDData exposure and background model in ADU. The exposure has a
standard deviation plane with missing entries for negative counts.

```python
from astropy import units as u
import rastropy

gain = 1.1 * u.electron / u.adu
original = ccd.subtract(sky).multiply(gain)
with rastropy.accelerate_uncertainties():
    errors = ccd.subtract(sky).multiply(gain)
with rastropy.accelerate_uncertainties(ccd_arithmetic=True) as run:
    accelerated = ccd.subtract(sky).multiply(gain)
print(run.arithmetic, run.propagated, run.copies, run.restored)
```

**Errors** runs supported standard deviation calculations in Rust.
**CCD mode** adds arithmetic on the pixels in the same loop and a
Python/NumPy copy path. The right column compares CCD mode with Astropy.
A value below one indicates a slowdown. Each size ran on its own host.
Only compare bars within a row. A dash means the stock repeat failed
the stability check.

<picture>
  <source media="(max-width: 640px)" srcset="calibrate-mobile.svg">
  <img src="calibrate.svg" alt="CCD mode versus Astropy for background subtraction and gain correction. Medium 0.82×, large 1.16× and full 1.20×.">
</picture>

Stock Astropy was fastest on the small crop. Errors alone won on both
larger frames. For the full frame, turning CCD mode on increased the
time from 61.36 to 66.19 ms. The arithmetic option stays off by default.

## Individual operations

The isolated calls include entering and leaving the scope every time.
The combined case above enters it once for both operations.

### Gain correction

<picture>
  <source media="(max-width: 640px)" srcset="multiply-mobile.svg">
  <img src="multiply.svg" alt="ccd.multiply(gain) in CCD mode relative to Astropy. Medium 0.98×, large 1.50× and full 1.50×.">
</picture>

### Background subtraction

<picture>
  <source media="(max-width: 640px)" srcset="subtract-mobile.svg">
  <img src="subtract.svg" alt="ccd.subtract(sky) in CCD mode relative to Astropy. Medium 0.59×, large inconclusive and full 0.90×.">
</picture>

### Copying pixels and uncertainties

<picture>
  <source media="(max-width: 640px)" srcset="copy-mobile.svg">
  <img src="copy.svg" alt="ccd.copy() in CCD mode relative to Astropy. The two smaller comparisons failed the repeat check. Full frame 1.50×.">
</picture>

## Recheck the data

From a uv checkout with Python 3.12, these checks use the archived
records. The `--git` option also needs the timed revision in local history.

```sh
study=docs/benchmarks/development327
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B -m scripts.ccd_charts --check
uv run --locked python -B -m pytest -q tests/test_ccd_arithmetic.py
```

The [workflow](../../../.github/workflows/ccd-arithmetic.yml) contains the
input URLs, extraction commands, locked consumer and release build.
[Replay](replay.py) takes the downloaded guide and extracted FITS file
as positional inputs and produces fresh stock and scoped observations
without running the timing schedule. [Upstream](upstream.py) takes
`stock` or `scoped` and an output JSON path. Use the same consumer with
`uv run --project docs/benchmarks/development267/consumer --locked --with pytest==9.2.0`
and make the compiled package available on `PYTHONPATH` for scoped runs.
