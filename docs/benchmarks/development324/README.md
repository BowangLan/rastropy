# SkyCoord on ZTF positions and SDSS quasar names

[Times and uncertainty](REPORT.md) · [Supported input](../../angle-parsing.md#combined-sky-positions) ·
[Behavior and limits](PROOF.md) · [ZTF experiment](METHOD.md) · [SDSS experiment](SDSS.md)

Use the same Astropy class in both calls. Inside the scope, Rust reads
each coordinate string directly from your list. Astropy builds the frame
and transforms the coordinates. Unsupported inputs go to Astropy.

## ZTF decimal coordinates

The first chart times only the constructor with a list already in memory.
We formatted decimal pairs from ZTF DR24 to eight decimal places.

```python
from pathlib import Path
from astropy.coordinates import SkyCoord
import rastropy

lines = Path("targets.txt").read_text(encoding="ascii").splitlines()
original = SkyCoord(lines, unit="deg")
with rastropy.accelerate_angle_parsing():
    accelerated = SkyCoord(lines, unit="deg")
```

<picture>
  <source media="(max-width: 640px)" srcset="ztf-constructor-mobile.svg">
  <img src="ztf-constructor.svg" alt="SkyCoord with accelerate_angle_parsing ran 65.48×, 99.73× and 106.93× as fast as Astropy on lists of 8,192, 65,536 and 262,144 ZTF positions.">
</picture>

**What changed in Rust?** The [previous build](https://github.com/BowangLan/rastropy/commit/1dc442a798b26817f370bb1b00c931adf617a2bf)
copied the whole list into a padded Unicode array. The [new build](https://github.com/BowangLan/rastropy/commit/58280dd0050be7cad731ab2bcc28e956aff62628)
uses a 32-character buffer per scan and reuses the Python argument tuple
for unit lookups. At 262,144 positions, the earlier build took 231.206 ms
and the new one took 161.755 ms on the same host. Median peak process
memory fell from 155.9 to 134.0 MiB.

Only the largest constructor run cleared 100× against stock Astropy with
the entire 95% interval above 100×. The interval at 65,536 positions was
96.29–100.32×. Each size ran on a different CPU. Compare within rows.

## ZTF file to file

The second chart adds reading the target list, entering and leaving the
scope, transforming to Galactic coordinates and writing longitude and
latitude. The constructor is already included in these times.

<picture>
  <source media="(max-width: 640px)" srcset="ztf-total-mobile.svg">
  <img src="ztf-total.svg" alt="The complete file jobs with accelerate_angle_parsing ran 22.33×, 30.25× and 33.17× as fast as Astropy on 8,192, 65,536 and 262,144 ZTF positions.">
</picture>

**For a strictly numeric file**, NumPy and stock Astropy gave the shortest
file times at every size. At 262,144 positions this took 0.402 s compared
with 0.532 s for Rastropy and 17.614 s for stock Astropy on strings.
A numeric reader requires a suitable file format.

```python
import numpy as np
from astropy.coordinates import SkyCoord

ra, dec = np.loadtxt("targets.txt", unpack=True)
gal = SkyCoord(ra, dec, unit="deg").galactic
np.savetxt("galactic.txt", np.column_stack((gal.l.deg, gal.b.deg)), fmt="%.8f")
```

## SDSS quasar names

Start with 105,783 DR7 names in memory. Both calls yield the same mask
of **73,277** objects with absolute Galactic latitude of at least 45°.
Positions encoded in names have lower precision than the catalog astrometry.

```python
import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord
import rastropy

# Each name has the same format as J000006.53+003055.2.
def select(names):
    sky = SkyCoord(names, unit=(u.hourangle, u.deg))
    return np.abs(sky.galactic.b) >= 45 * u.deg

original = select(names)
with rastropy.accelerate_angle_parsing():
    accelerated = select(names)
np.testing.assert_array_equal(original, accelerated, strict=True)
```

The [timed selection](REPORT.md#sdss--galactic-latitude-selection)
includes the transformation and scope overhead. It took **10.117 s with
Astropy and 0.102 s with Rastropy**. The paired estimate of 100.32× has
a 95% interval of 98.66–101.17×, so the study cannot establish 100× for
this selection. The [fixed-layout reader](../../../benchmarks/coordinate_text.py)
took 39.489 ms. It assumes known digit positions in validated 19-character
names. Use a general parser for mixed formats.

## Check the results

The [ZTF run](https://github.com/BowangLan/rastropy/actions/runs/50258026522)
and [SDSS run](https://github.com/BowangLan/rastropy/actions/runs/50259038024)
used one CPU each per job. Timings exclude warm-up. Each speedup is the
median of within-round ratios. All seven wall-time repeat intervals fell
inside the required 0.95–1.05 range. These are examples of specific calls
and jobs. The [ten-project result](../../workflow-timings.md) is unchanged.

From the repository root with the [uv environment](../../../README.md#install-with-uv)
installed, check the archived records, the row representation and the charts
offline. These commands require no survey download.

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development324
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B -m scripts.position_charts --check
uv run --locked --no-sync python -B -m scripts.compare_benchmarks --check
uv run --locked --no-sync python -B -m pytest -q tests/test_coordinate_text.py
```

Use `verify.py --git` with a full Git history to check source identities.
Add `--with-sdss` after following the [download step](../../../.github/workflows/sdss-names.yml).
For the [complete untimed ZTF replay](full.json), use the [same input and environment](../../../.github/workflows/ztf-sequences.yml)
and run `.venv/bin/python -sB docs/benchmarks/development323/full.py "$RUNNER_TEMP/ztf.parquet"`.
