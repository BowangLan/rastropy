# Moving 6.3 million Gaia stars to J2025

The full job saved **0.71 s** at the median on one CPU. Rust helped
most with the conversion between coordinate representations. ERFA
still propagates each star. The file includes IDs and positions in
the input order. All 288 timed visits matched the original FITS bytes,
coordinate state checks and warning observations at their own size.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Original Astropy vs. Rastropy, 6,306,468 stars. Full file job 6.803 s vs 6.092 s. Lightkurve correction 6.568 s vs 5.868 s. SkyCoord.apply_space_motion 6.000 s vs 5.409 s. Conversion 1.876 s vs 0.526 s.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development365/compare.html)
and open it locally. Select a file size to see the code, time saved,
second Astropy run and paired intervals. Each pair uses its own scale.
The two public method measurements overlap with the work inside
Lightkurve. Adding the four times would count work more than once.

## Which call changes?

```python
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.time import Time
import rastropy as rt

# Each array has one finite value per star. Gaia pmra includes cos(dec).
def directions(ra, dec, pmra, pmdec):
    return SkyCoord(
        ra=ra * u.deg, dec=dec * u.deg,
        pm_ra_cosdec=pmra * u.mas / u.yr, pm_dec=pmdec * u.mas / u.yr,
        frame="icrs", obstime=Time(2016.0, format="jyear", scale="tcb"),
    )

a = directions(ra, dec, pmra, pmdec)
b = directions(ra, dec, pmra, pmdec)
target = Time(2025.0, format="jyear", scale="tcb")
original = a.apply_space_motion(new_obstime=target)
with rt.accelerate_space_motion():
    fast = b.apply_space_motion(new_obstime=target)
```

With no distance, ERFA can warn that it supplied one. Both versions
of this public call preserve that warning. The benchmark also checks
the case where Lightkurve deliberately suppresses it. Keep the
catalog's angular units, proper motion convention and epoch. See the
[scope and fallback conditions](../../coordinates.md#stellar-proper-motion).

<picture>
  <source media="(max-width: 640px)" srcset="motion-mobile.svg">
  <img src="motion.svg" alt="SkyCoord.apply_space_motion speedups at 16,384, 131,072, 613,898 and 6,306,468 stars were 1.16×, 1.11×, 1.10× and 1.11×.">
</picture>

The [Python scope](../../../src/rastropy/coordinates/_space_motion.py)
recognizes supported conversions. [Rust](../../../rust/src/space_motion.rs)
projects the unit direction and proper motion into the basis Astropy
requests. `stars.data.represent_as` on a prepared frame alone leaves
the epoch unchanged. That is the operation timed below.

<picture>
  <source media="(max-width: 640px)" srcset="basis-mobile.svg">
  <img src="basis.svg" alt="Spherical conversion speedups at the four sizes were 4.04×, 3.62×, 3.59× and 3.57×.">
</picture>

## How much does an existing application gain?

The [Lightkurve helper](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/interact.py#L91-L120)
builds the SkyCoord, advances the positions and returns angles and a flag
for a sky overlay. We run this function unmodified on prepared Gaia DR3
directions. There is no network request or rendering in the timed job.

<picture>
  <source media="(max-width: 640px)" srcset="helper-mobile.svg">
  <img src="helper.svg" alt="Lightkurve correction speedups at these sizes were 1.19×, 1.15×, 1.11× and 1.12×.">
</picture>

The [complete example](../../../examples/gaia_motion.py) reads
a local FITS catalog, passes up to 131,072 rows per call and writes
the output. Scope setup and teardown are included here. Each process
is already running and input pages are warm.

```python
from examples.gaia_motion import advance
from lightkurve.interact import _correct_with_proper_motion as correct
import rastropy as rt

original = advance(path, "stock.fits", correct=correct)
with rt.accelerate_space_motion():
    fast = advance(path, "fast.fits", correct=correct)
```

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="Full FITS job speedups were 1.14×, 1.13×, 1.11× and 1.11× in increasing size order.">
</picture>

The largest run used 49 blocks. The second original process ran
about 3% slower than the first on this file job. The paired ratio
uses the first process throughout, following the [fixed protocol](METHOD.md).
These prefixes share data from six sky tiles and describe one host.
They do not change the [ten-project tally](../../workflow-timings.md).

## How to check the numbers

[All wall and CPU times, intervals, RSS and raw records](REPORT.md) ·
[Gaia input, attribution and reproduction](METHOD.md) ·
[Conditional proofs, empirical tests and gaps](PROOF.md) ·
[Recorded run](https://github.com/BowangLan/rastropy/actions/runs/50594539933)

From a checkout containing the measured commit and the locked
Python 3.12 environment, replay the reports without fetching Gaia.

```bash
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development365
uv run --locked --python 3.12 python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
