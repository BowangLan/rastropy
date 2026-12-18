# CCDData arithmetic on Palomar exposures

[All timings and intervals](REPORT.md) · [Five-process method](METHOD.md) ·
[Proof obligations and tests](PROOF.md) · [Interactive charts](compare.html) ·
[Public measurements](https://github.com/BowangLan/rastropy/actions/runs/50274855023)

On the medium frame the [earlier benchmark](../development327/README.md)
found that subtracting a background and applying a gain took longer
with CCD mode than with Astropy. Here we time both versions on the same
CPU. On 512 × 544 pixels, the prior CCD mode took **2.707 ms**, stock
Astropy took **2.350 ms** and current CCD mode took **1.255 ms**.
Current ran 2.145× as fast as prior (95% interval 2.106–2.174×).
On 1,536 × 1,568 pixels the corresponding improvement was 1.676×
(1.668–1.691×). The full 4,128 × 2,080 frame took **29.918 ms**
with current CCD mode. That is 2.468× as fast as stock (2.410–2.505×)
and 1.844× as fast as prior CCD mode (1.797–1.887×).

## What runs in each bar?

| Bar | Operation |
|---|---|
| Astropy | Original CCDData methods |
| Errors | Rastropy propagates independent standard deviations in Rust |
| Prior | [Earlier CCD mode](https://github.com/BowangLan/rastropy/commit/84c165de03f4c81452afa15f4c2cb23b473e1f67) also computes pixels in Rust |
| Current | Same call with tiled arithmetic and the new scope entry checks |

The speedup column compares current CCD mode with stock Astropy.
Compare bars within each row. The rows use separate hosts. The original
packages run a second time in another process. A dash means the paired
stock repeat interval exceeded the allowed 0.95–1.05 range. The
[report](REPORT.md) retains the raw times and control intervals.

## Background subtraction and gain

Start with a calibrated CCDData exposure in ADU, its standard deviation
plane and a background CCDData with the same shape and units. The
[worker](../development313/run.py) prepares them from the same recorded
exposure for each run. Scope entry and exit are included once per pair
of calls. All data are in memory when the clock starts.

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

<picture>
  <source media="(max-width: 640px)" srcset="calibrate-mobile.svg">
  <img src="calibrate.svg" alt="Sky subtraction and gain correction with accelerate_uncertainties. Current CCD mode ran 1.84×, 1.97× and 2.47× as fast as Astropy on the medium, large and full frames.">
</picture>

## Individual operations

These clocks include starting and closing the scope separately for each
method. The first two use Rust for both pixels and standard deviations.
The copy path uses Python and NumPy in both releases.

### Multiply by the detector gain

<picture>
  <source media="(max-width: 640px)" srcset="multiply-mobile.svg">
  <img src="multiply.svg" alt="Gain correction in current CCD mode. The medium repeat was unstable. Large and full frames ran 2.62× and 2.75× as fast as Astropy.">
</picture>

### Subtract the measured background

<picture>
  <source media="(max-width: 640px)" srcset="subtract-mobile.svg">
  <img src="subtract.svg" alt="Background subtraction in current CCD mode relative to Astropy. Medium 1.33×, large 1.96× and full 1.93×.">
</picture>

### Copy the image and standard deviations

<picture>
  <source media="(max-width: 640px)" srcset="copy-mobile.svg">
  <img src="copy.svg" alt="Image copying in current CCD mode relative to Astropy. Medium and large repeats were unstable. The full frame ran 1.50× as fast as Astropy.">
</picture>

The full-frame copy was faster than Astropy. Its timing against prior
CCD mode was inconclusive (1.000× with a 0.993–1.025× interval).
The stock repeats disagreed on the medium gain correction and the two
smaller copies. No speedups are claimed for those three cases.

## How much did the complete CCDProc guide improve?

All 31 statements ran in **81.31 ms with stock packages**, 13.61 ms
with errors alone, 13.11 ms with prior CCD mode and **12.39 ms with
current CCD mode**. Each Rastropy configuration also enabled the
default `accelerate_ccdproc()` scope. The 40 paired rounds measured
6.565× over stock (6.513–6.599×) and 1.058× over prior CCD mode
(1.051–1.061×). This is the only result here that enters the
[ten-project comparison](../../workflow-timings.md).

The earlier guide report measured 7.339× on an AMD runner. This study
used an Intel runner for the guide. Compare current and prior directly
on this host when assessing the change. The guide contains a different
mixture of operations on a much smaller image than the Palomar tests.

## Verify the measurements

Run these commands at the repository root with Python 3.12. The
`--git` check needs the measured commit in local history. The remaining
checks work using the archived data.

```sh
study=docs/benchmarks/development328
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/panel.py" | cmp - "$study/compare.html"
uv run --locked python -B -m scripts.ccd_charts --check
uv run --locked python -B -m pytest -q tests/test_ccd_arithmetic.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The [workflow](../../../.github/workflows/ccd-tiles.yml) fetches the
guide and Palomar data, builds both releases and runs the locked
consumer. For an independent local replay use the
[same stock and scoped workers](../development327/replay.py) with the
extracted guide and FITS image. The [upstream runner](../development327/upstream.py)
uses the same consumer with pytest 9.2.0 in two separate processes.
