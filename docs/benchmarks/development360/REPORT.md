# Astropy and Rastropy on image metadata and BASS detectors

[Charts and example](README.md) · [Design and inputs](METHOD.md) · [Parity limits](PROOF.md)

The first two tables report the corrected version. Speedups are medians
of paired wall-time ratios with 95% bootstrap intervals. Each row has an
independent stock process as a noise check. The copies scope and NumPy
formula are separate comparisons to stock. Neither contributes to
Rastropy's speedup. Do not compare absolute times across different hosts.

Prepared calls include one scope entry per batch, normalized by the
number of calls. Projected sizes refer to the plane at the reference
pixel. The M17 planner uses all eight WCS inputs and returns a shape
and projection, with no image resampling. The catalog jobs include
opening a compressed table, cutting rows, measuring and writing FITS.
Imports, network transfer and interpreter startup are outside the clock.

## Corrected import behavior

[Source](https://github.com/BowangLan/rastropy/commit/83350c8515f56a2bde62a45b3cfb39240321be2e) · [Actions run](https://github.com/BowangLan/rastropy/actions/runs/50571513030)

### Image calls in microseconds

`copies` uses `accelerate_wcs_copies()`. `axes` uses `accelerate_wcs_axes()`.
The two are timed independently. HI4PI includes a velocity axis, so
the scale vector for the full cube combines different physical units.
`w.celestial` selects just the sky axes.

| Data | Call | Astropy | axes | Speedup | Decision | Stock / repeat | copies | Astropy / copies |
|---|---|---:|---:|---:|---|---:|---:|---:|
| [HI4PI](sky.json) | `w.celestial` | 40.139 | 18.608 | 2.159× [2.059, 2.185] | Faster | 0.998× [0.983, 1.006] | 32.065 | 1.256× [1.216, 1.271] |
| [HI4PI](sky.json) | `utils.proj_plane_pixel_scales(w)` | 4.165 | 3.884 | 1.070× [1.058, 1.079] | Faster | 1.016× [1.008, 1.020] | 4.163 | 0.996× [0.990, 1.005] |
| [HI4PI](sky.json) | `utils.proj_plane_pixel_area(w)` | 50.423 | 24.208 | 2.085× [2.064, 2.114] | Faster | 0.981× [0.971, 0.990] | 39.531 | 1.277× [1.254, 1.295] |
| [HI4PI](sky.json) | `w.proj_plane_pixel_scales()` | 41.628 | 40.525 | 1.023× [1.019, 1.031] | Inconclusive | 0.999× [0.993, 1.008] | 42.270 | 0.985× [0.982, 0.991] |
| [HI4PI](sky.json) | `utils.proj_plane_pixel_scales(w.celestial)` | 49.312 | 22.011 | 2.233× [2.167, 2.269] | Faster | 0.980× [0.963, 0.989] | 39.447 | 1.244× [1.219, 1.257] |
| [2MASS](sky.json) | `tiles[0].celestial` | 141.905 | 99.014 | 1.434× [1.423, 1.440] | Faster | 0.965× [0.958, 0.981] | 142.777 | 0.990× [0.986, 0.999] |
| [2MASS](sky.json) | `find_optimal_celestial_wcs(prepared)` | 20,003.001 | 19,852.077 | 1.008× [1.001, 1.010] | Inconclusive | 0.994× [0.991, 1.001] | 20,262.297 | 0.986× [0.980, 0.989] |
| [HHLI](map.json) | `w.celestial` | 34.205 | 17.085 | 1.999× [1.981, 2.012] | Faster | 1.041× [1.035, 1.047] | 27.437 | 1.247× [1.240, 1.253] |
| [HHLI](map.json) | `utils.proj_plane_pixel_scales(w)` | 4.007 | 3.928 | 1.017× [1.010, 1.021] | Inconclusive | 1.018× [1.014, 1.023] | 3.950 | 1.015× [1.011, 1.017] |
| [HHLI](map.json) | `utils.proj_plane_pixel_area(w)` | 44.559 | 22.396 | 1.986× [1.973, 2.006] | Faster | 1.034× [1.026, 1.042] | 35.427 | 1.259× [1.246, 1.270] |
| [HHLI](map.json) | `w.proj_plane_pixel_scales()` | 15.035 | 14.334 | 1.045× [1.039, 1.056] | Inconclusive | 1.009× [1.006, 1.017] | 14.617 | 1.029× [1.022, 1.038] |
| [HHLI](map.json) | `utils.proj_plane_pixel_scales(w.celestial)` | 44.200 | 20.916 | Withheld | Unstable | 1.047× [1.039, 1.054] | 35.624 | Withheld |

### DR9 BASS file jobs in milliseconds

The array alternative uses NumPy directly on normalized CD matrices.
It omits WCS construction and validation and requires a code change.

| Records | Astropy | axes | Astropy / axes | Decision | Stock / repeat | NumPy | Astropy / NumPy |
|---:|---:|---:|---:|---|---:|---:|---:|
| [1,024](medium.json) | 356.501 | 340.158 | 1.052× [1.043, 1.060] | Faster | 1.004× [0.995, 1.007] | 284.891 | 1.249× [1.243, 1.255] |
| [16,384](large.json) | 2,420.823 | 1,961.718 | 1.235× [1.230, 1.239] | Faster | 0.997× [0.994, 1.000] | 319.245 | 7.584× [7.563, 7.602] |
| [132,312](super.json) | 8,551.915 | 6,388.133 | 1.340× [1.333, 1.345] | Faster | 0.984× [0.979, 0.987] | 311.898 | 27.435× [27.085, 27.541] |

## Earlier build before the import fix

[Source](https://github.com/BowangLan/rastropy/commit/c81383b324a98839e98f6eb3a3b46e5162aae050) · [Actions run](https://github.com/BowangLan/rastropy/actions/runs/50570984228)

### Image calls in microseconds

`copies` uses `accelerate_wcs_copies()`. `axes` uses `accelerate_wcs_axes()`.
The two are timed independently. HI4PI includes a velocity axis, so
the scale vector for the full cube combines different physical units.
`w.celestial` selects just the sky axes.

| Data | Call | Astropy | axes | Speedup | Decision | Stock / repeat | copies | Astropy / copies |
|---|---|---:|---:|---:|---|---:|---:|---:|
| [HI4PI](first/sky.json) | `w.celestial` | 28.785 | 13.928 | 2.037× [2.019, 2.097] | Faster | 1.024× [1.011, 1.033] | 23.618 | 1.220× [1.179, 1.229] |
| [HI4PI](first/sky.json) | `utils.proj_plane_pixel_scales(w)` | 3.183 | 2.938 | 1.084× [1.075, 1.102] | Faster | 1.003× [0.984, 1.015] | 3.151 | 1.013× [0.991, 1.021] |
| [HI4PI](first/sky.json) | `utils.proj_plane_pixel_area(w)` | 31.691 | 15.811 | 2.003× [1.920, 2.045] | Faster | 1.012× [0.985, 1.020] | 25.536 | 1.228× [1.201, 1.272] |
| [HI4PI](first/sky.json) | `w.proj_plane_pixel_scales()` | 29.812 | 31.008 | 0.958× [0.943, 0.980] | Inconclusive | 0.990× [0.966, 1.003] | 29.519 | 0.996× [0.993, 1.013] |
| [HI4PI](first/sky.json) | `utils.proj_plane_pixel_scales(w.celestial)` | 30.929 | 15.654 | 2.016× [1.940, 2.060] | Faster | 0.992× [0.963, 1.019] | 25.638 | 1.204× [1.161, 1.247] |
| [2MASS](first/sky.json) | `tiles[0].celestial` | 104.023 | 70.097 | 1.503× [1.460, 1.519] | Faster | 0.994× [0.984, 1.007] | 105.890 | 0.989× [0.962, 1.004] |
| [2MASS](first/sky.json) | `find_optimal_celestial_wcs(prepared)` | 14,636.947 | 14,760.347 | 0.989× [0.982, 1.008] | Inconclusive | 0.981× [0.969, 1.000] | 14,905.264 | 0.985× [0.977, 1.003] |
| [HHLI](first/map.json) | `w.celestial` | 60.598 | 26.883 | 2.246× [2.240, 2.264] | Faster | 0.996× [0.991, 1.012] | 48.916 | 1.242× [1.224, 1.252] |
| [HHLI](first/map.json) | `utils.proj_plane_pixel_scales(w)` | 5.637 | 4.892 | 1.154× [1.145, 1.158] | Faster | 1.007× [1.005, 1.012] | 5.689 | 0.991× [0.989, 0.993] |
| [HHLI](first/map.json) | `utils.proj_plane_pixel_area(w)` | 89.600 | 50.677 | 1.773× [1.750, 1.790] | Faster | 0.999× [0.990, 1.008] | 75.863 | 1.184× [1.175, 1.191] |
| [HHLI](first/map.json) | `w.proj_plane_pixel_scales()` | 23.052 | 21.067 | 1.092× [1.081, 1.105] | Faster | 1.013× [1.003, 1.018] | 23.043 | 0.999× [0.994, 1.005] |
| [HHLI](first/map.json) | `utils.proj_plane_pixel_scales(w.celestial)` | 86.742 | 37.811 | 2.291× [2.275, 2.307] | Faster | 1.006× [1.003, 1.014] | 73.983 | 1.170× [1.165, 1.176] |

### DR9 BASS file jobs in milliseconds

The array alternative uses NumPy directly on normalized CD matrices.
It omits WCS construction and validation and requires a code change.

| Records | Astropy | axes | Astropy / axes | Decision | Stock / repeat | NumPy | Astropy / NumPy |
|---:|---:|---:|---:|---|---:|---:|---:|
| [1,024](first/medium.json) | 442.129 | 413.136 | 1.071× [1.068, 1.073] | Faster | 0.996× [0.994, 0.998] | 307.265 | 1.438× [1.433, 1.440] |
| [16,384](first/large.json) | 1,352.620 | 1,064.129 | Withheld | Unstable | 1.008× [0.988, 1.053] | 263.140 | Withheld |
| [132,312](first/super.json) | 4,995.275 | 3,772.254 | 1.324× [1.313, 1.334] | Faster | 0.992× [0.983, 0.999] | 254.149 | 19.795× [19.615, 19.953] |

## Cumulative peak RSS in MiB

Peak process memory includes setup, retained outputs and validation.
The alternative uses the copy scope for images and direct NumPy for
tables. An individual method cannot be assigned the full process peak.

| Campaign | Input | CPU | Astropy | Repeat | Alternative | axes |
|---|---|---|---:|---:|---:|---:|
| primary | sky | AMD EPYC 9V74 80-Core Processor | 163.8 | 163.7 | 164.0 | 164.2 |
| primary | map | AMD EPYC 9V74 80-Core Processor | 243.6 | 243.4 | 243.8 | 243.6 |
| primary | medium | INTEL(R) XEON(R) PLATINUM 8573C | 235.4 | 234.0 | 235.1 | 238.0 |
| primary | large | AMD EPYC 7763 64-Core Processor | 247.0 | 247.1 | 233.6 | 240.6 |
| primary | super | AMD EPYC 9V74 80-Core Processor | 398.8 | 398.6 | 258.7 | 328.4 |
| first | sky | AMD EPYC 9V45 96-Core Processor | 163.6 | 163.5 | 164.2 | 164.1 |
| first | map | AMD EPYC 7763 64-Core Processor | 241.7 | 241.4 | 245.3 | 245.1 |
| first | medium | AMD EPYC 7763 64-Core Processor | 233.6 | 235.1 | 233.3 | 237.9 |
| first | large | Intel(R) Xeon(R) 6973P-C | 247.4 | 247.4 | 235.1 | 241.0 |
| first | super | AMD EPYC 9V45 96-Core Processor | 398.8 | 398.8 | 258.7 | 328.5 |

All image rows use 24 measured rounds, all file rows 12, after one
unscored warm-up. Each job uses one logical CPU. The 10,000 resamples
keep paired measurements together. A gain needs a median above 1.05×
and an interval wholly above 1×. A loss needs a median below 0.95× and
an interval wholly below 1×. Other differences are inconclusive. If the
entire repeat interval does not fit inside 0.95–1.05× we mark the
comparison unstable and withhold the ratio. These are within-run
intervals and do not measure performance variation across computers.

All arms matched the recorded Astropy outputs across both revisions
and the [separate local run](reference.json). These checks are empirical.
No case here adds a project to the [workflow comparison](../../workflow-timings.md).
