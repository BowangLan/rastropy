# Which sky projection calls get faster?

[All 15 comparisons](REPORT.md) · [Inputs and timing design](METHOD.md) · [Parity and limits](PROOF.md) · [Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development360/compare.html)

On an HI4PI radio cube, extracting the sky projection and measuring
its two pixel scales took **49.31 µs with Astropy and 22.01 µs with
Rastropy**. That is **2.23×** on the combined call. On a survey file
with 132,312 usable detector records, the full job took **8.552 s
and 6.388 s**, a **1.34×** speedup.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="HI4PI sky selection 2.16× and sky selection with pixel scales 2.23×. Herschel area 1.99×. M17 mosaic planning 1.01× with no clear gain. DR9 BASS file job 1.34×.">
</picture>

Shorter bars are faster. Compare within each row. The two bars use
the same unit and the same linear scale. Speedups and time saved
come from paired rounds. The blue bar uses the unmodified Astropy
call. The red bar uses that call inside `rt.accelerate_wcs_axes()`.

## What changes in Python?

```python
from astropy.wcs import WCS, utils
import rastropy as rt

w = WCS(naxis=3)
w.wcs.ctype = ["RA---TAN", "DEC--TAN", "FREQ"]
w.wcs.cdelt = [-0.005, 0.004, 1e6]
w.pixel_shape = (1024, 512, 64)

original = utils.proj_plane_pixel_scales(w.celestial)
with rt.accelerate_wcs_axes(), rt.capture_dispatch() as audit:
    accelerated = utils.proj_plane_pixel_scales(w.celestial)

assert original.tobytes() == accelerated.tobytes()
print(accelerated, audit)
```

The two projected lengths are 0.005 and 0.004 degrees. Resolve the
function through `utils` inside the block. A function imported directly
before entering the block keeps its old binding. For repeated calls,
move the block outside the loop. The measurements exclude dispatch
logging and include one scope entry and exit per batch or file job.

| Original expression | Astropy work | What changes under Rastropy |
|---|---|---|
| `w.celestial` | Copy the WCS and label axes before WCSLIB selects them | [Rust](../../../rust/src/wcs_axes.rs) tracks the selected names and sizes on supported fresh objects |
| `utils.proj_plane_pixel_scales(w)` | Construct the normalized matrix and take column norms | Rust evaluates the small matrix and lengths in one loop |
| `utils.proj_plane_pixel_area(w)` | Select sky axes and compute a determinant | The selection can use Rust. The determinant stays in NumPy |
| `w.proj_plane_pixel_scales()` | Measure lengths and create quantities | Astropy creates the same unit-bearing values after the Rust calculation |
| `utils.proj_plane_pixel_scales(w.celestial)` | Select the sky axes before measuring lengths | Both operations can use Rust |

These quantities describe the projection plane at the reference
pixel. They omit distortion corrections and curvature of the sky.
WCSLIB performs the projection and selection in both versions.

## Radio cube and far-infrared image

The HI4PI header describes 150 × 150 sky pixels and 450 velocity
channels. The full scale vector mixes degrees and velocity units.
The last row selects the two spatial scales. The image values are
never loaded by these calls.

<picture>
  <source media="(max-width: 640px)" srcset="cube-mobile.svg">
  <img src="cube.svg" alt="HI4PI. Sky axes 2.16×. All three lengths 1.07×. Pixel area 2.09×. With units 1.02× with no clear gain. Sky axes then lengths 2.23×.">
</picture>

The Herschel 350 µm map already has two sky axes. The separate
Astropy processes disagreed on the combined call. The 95% repeat
interval reached 1.054×, beyond the declared 1.05× limit. The
timings remain visible and the ratio is withheld.

<picture>
  <source media="(max-width: 640px)" srcset="map-mobile.svg">
  <img src="map.svg" alt="Herschel. Sky axes 2.00×, scales 1.02× with no clear gain, area 1.99×, scales with units 1.05× below the gain threshold before rounding. Combined call withheld due to a noisy repeat.">
</picture>

## Does copying one tile predict mosaic performance?

For M17 the code first calls `pixel_to_world` on each tile. The WCS
now carries a cached FK5 frame. [Rust](../../../rust/src/wcs_components.rs)
can copy that cache. Astropy still runs `WCS.sub`. Selecting a single
tile's sky WCS was **1.43×** faster. Planning the output grid with
`reproject.mosaicking.find_optimal_celestial_wcs(prepared)` took about
20 ms in both versions. This comparison stops at the plan. For the
full mosaic, see [reprojection through plotting](../development356/README.md).

<picture>
  <source media="(max-width: 640px)" srcset="m17-mobile.svg">
  <img src="m17.svg" alt="Selecting the cached sky WCS on one 2MASS tile 1.43×. Planning the mosaic of eight tiles 1.01× with no clear gain.">
</picture>

## From the Legacy Surveys table to FITS

The [original example](../../../examples/legacy_pixel_scales.py)
reads the same 146,792-row compressed table at each size. It selects
the first 1,024, the first 16,384 or all 132,312 records with no
quality flags, builds TAN models from the supplied coefficients and
writes two scales and an area for each detector. The selected rows
cover 257, 4,102 and 33,127 exposures. See the
[commands and input checksum](../../scripts.md#measuring-projected-pixel-sizes).

<picture>
  <source media="(max-width: 640px)" srcset="bass-mobile.svg">
  <img src="bass.svg" alt="Reading BASS FITS, measuring and writing FITS. 1,024 records 1.05×, 16,384 records 1.24× and 132,312 records 1.34×.">
</picture>

The medium ratio before rounding is 1.052×. All file jobs include
opening and decompressing the original table. Their relative gains
grow as more WCS models are constructed. Each size ran on its own
host, so comparisons are meaningful within a size.

## When can I skip the WCS loop?

If your inputs already supply normalized two-dimensional CD matrices
in degrees per pixel and you need just the projection-plane values,
you can change the program. The [NumPy control](run.py) takes column
norms and absolute determinants on the whole stack of matrices.
This skips constructing and validating individual WCS objects.
The equations do not account for arbitrary unit conversions, missing
axes, distortion or invalid models.

```python
import numpy as np

# cd.shape == (number_of_detectors, 2, 2)
scales_deg = np.sqrt((cd**2).sum(axis=1, dtype=float))
area_deg2 = np.abs(np.linalg.det(cd))
```

| Detectors | Astropy | Rastropy, unchanged calls | NumPy, rewritten loop |
|---:|---:|---:|---:|
| 1,024 | 356.5 ms | 340.2 ms | 284.9 ms |
| 16,384 | 2,420.8 ms | 1,961.7 ms | 319.2 ms |
| 132,312 | 8,551.9 ms | 6,388.1 ms | 311.9 ms |

The NumPy rewrite gave **27.44×** on the largest file job. The Rust
speedup for unchanged Astropy calls remains **1.34×**. All three
versions produced identical files at every size.

## How strong is the evidence?

Ten of 15 comparisons met the gain rule. Four differences were
inconclusive and one had an unstable control. These are related
measurements on selected inputs. They add no votes to the
[ten-project comparison](../../workflow-timings.md).

The [predeclared design](METHOD.md) uses the second campaign for
every headline after a fix to import identity. The [report](REPORT.md)
keeps the first campaign separate. Download failures before warm-up
were retried. No measured rounds were replaced. On each host, all
timed calls matched their Astropy warm-up. The [local Astropy process](reference.py)
also checked record order, labels and values after reopening the files.
It used `hypot` for lengths and a two-dimensional cross product for area.
The largest observed relative difference from this separate formula was
under 4 × 10⁻¹⁵. The measured WCS checks use exact header, shape, unit and
five-position observations. The [proof obligations](PROOF.md) describe
which additional properties still require assumptions.

To check the published records without downloading survey data, run
the following from a full clone. Omit `--git` in a shallow checkout.

```sh
study=docs/benchmarks/development360
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked python "$study/verify.py" --git
uv run --locked python "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python "$study/charts.py" --check
node "$study/check_chart.mjs"
```

For the [additional reference check](reference.json), use the
[locked consumer](../development269/consumer/pyproject.toml) and a directory
of the [verified inputs](study.py) collected during replay.

```sh
PYTHONPATH="$PWD" uv run --locked --project docs/benchmarks/development269/consumer \
    python -Bs "$study/reference.py" "$PIXEL_INPUTS"
```
