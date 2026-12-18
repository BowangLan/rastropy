# Reading decimal coordinates with SkyCoord

[Timings, intervals and memory](REPORT.md) · [How to reproduce](METHOD.md) ·
[Parity and limits](PROOF.md) · [Supported input](../../angle-parsing.md#combined-sky-positions)

This study measured the earlier parser that copied Python strings into a Unicode array.
See the [new comparison on the same ZTF lists and SDSS names](../development324/README.md).

For 262,144 ZTF positions in a list of strings, the Astropy constructor
took **17.182 seconds**. The same call with Rastropy took **0.232 seconds**.
Rust parses both decimal fields. Astropy builds the ICRS frame and the
original SkyCoord object.

## Constructor

```python
from pathlib import Path
from astropy.coordinates import SkyCoord
import rastropy

# One RA and Dec pair per line, such as "13.98378400 -27.63908200".
lines = Path("targets.txt").read_text(encoding="ascii").splitlines()
original = SkyCoord(lines, unit="deg")
with rastropy.accelerate_angle_parsing():
    accelerated = SkyCoord(lines, unit="deg")
```

<picture>
  <source media="(max-width: 640px)" srcset="ztf-constructor-mobile.svg">
  <img src="ztf-constructor.svg" alt="SkyCoord with accelerate_angle_parsing on 8,192, 65,536 and 262,144 ZTF positions ran 44.37×, 66.43× and 74.34× as fast as Astropy.">
</picture>

## Reading through writing

The file job starts with the same decimal lists on disk and includes
the scope, conversion to Galactic coordinates and writing longitude and
latitude. Both paths use Astropy for the frame transformation.

<picture>
  <source media="(max-width: 640px)" srcset="ztf-total-mobile.svg">
  <img src="ztf-total.svg" alt="File jobs using accelerate_angle_parsing on 8,192, 65,536 and 262,144 positions ran 17.97×, 26.14× and 29.34× as fast as the original Astropy text workflow.">
</picture>

**If you control the file reader**, the fastest measured approach at
all three sizes was to load this strictly numeric file into two arrays
and use stock Astropy. On 262,144 positions the whole job took 0.402 s
this way, 0.598 s using Rastropy with strings and 17.547 s using
Astropy with strings. Keep strings if you need Astropy's parser and
fallback behavior. Numeric readers can reject other valid Astropy
coordinate formats.

```python
import numpy as np
from astropy.coordinates import SkyCoord

ra, dec = np.loadtxt("targets.txt", unpack=True)
sky = SkyCoord(ra, dec, unit="deg").galactic
np.savetxt("galactic.txt", np.column_stack((sky.l.deg, sky.b.deg)), fmt="%.8f")
```

The [worker](worker.py) measures both sections in the same visit. Compare
within rows. Times are medians and speedups are median paired ratios.
All six stock repeat intervals stayed within 5% of unity. Each size ran
on a different CPU, so differences between rows can also reflect hardware.
A [separate check](full.json) covered the entire 899,259-position list
without using its timings.

## Check the evidence

With the [uv environment](../../../README.md#install-with-uv) set up, run
these commands from the repository root. The verification uses saved
observations, so the survey download is optional.

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development323
uv run --locked --no-sync python "$study/verify.py"
uv run --locked --no-sync python "$study/prove.py"
uv run --locked --no-sync python -m scripts.position_charts --check
uv run --locked --no-sync python -m scripts.compare_benchmarks --check
```

Use `verify.py --git` with history containing the measured revision to
check the original source digests. To repeat the full-shard check, use
the [benchmark environment and input download](../../../.github/workflows/ztf-positions.yml)
and run `.venv/bin/python -sB "$study/full.py" "$RUNNER_TEMP/ztf.parquet"`.

## Original summary

<picture>
  <source media="(max-width: 640px)" srcset="ztf-positions-mobile.svg">
  <img src="ztf-positions.svg" alt="SkyCoord with accelerate_angle_parsing ran 74.34× as fast as Astropy on decimal ZTF positions. The file job including transformation to Galactic coordinates ran 29.34× as fast.">
</picture>
