# Reading unsigned pixels with fits.getdata · Hosted repeat

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/a339ff9b4547a8161d901b353965a726bde5d6d6) · [Hosted repeat](https://github.com/BowangLan/rastropy/actions/runs/50634414429/job/156264100279)

Compare **Astropy** to **Rastropy · unsigned** for the effect of
`accelerate_fits_getdata(unsigned=True)`. Two controls show the
general `accelerate_fits()` and the default `accelerate_fits_getdata()`.
The default delegates scaled planes. Every method performs the same
image calls. M13 and bias exports include the file write and close.
The mixed JWST job also returns 60 mapped arrays whose pixel access
can be deferred.

Host · INTEL(R) XEON(R) PLATINUM 8573C · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

This is the one additional hosted run requested in the [repeat plan](REPLICATION.md).
See the [comparison](CONFIRMATION.md) for the classification on each runner.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the four approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Read · M13 · read five images · 5 files · 5 planes

[Raw visits](repeat/m13.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 11.533 | 11.466 | 1.004× [0.998522, 1.009527] |
| Rastropy · general FITS | 7.788 | 7.717 | 1.006× [0.999045, 1.015582] |
| Rastropy · getdata default | 12.453 | 12.400 | 1.002× [0.993636, 1.009823] |
| Rastropy · unsigned | 4.922 | 4.905 | 0.996× [0.987771, 1.005024] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.485× [1.477631, 1.495952] | Faster | No |
| Astropy | Rastropy · getdata default | 0.930× [0.923522, 0.935988] | Slower | No |
| Astropy | Rastropy · unsigned | 2.346× [2.319348, 2.363913] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.625× [0.623150, 0.629642] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.583× [1.574668, 1.590418] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 2.528× [2.519176, 2.540260] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 11.534 | 11.469 | 70.516 | 69.125 |
| Rastropy · general FITS | 7.792 | 7.720 | 94.855 | 94.762 |
| Rastropy · getdata default | 12.457 | 12.402 | 95.141 | 95.199 |
| Rastropy · unsigned | 4.923 | 4.908 | 95.262 | 95.066 |

## Read · M13 · disable mapping · 5 files · 5 planes

[Raw visits](repeat/m13_copy.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 12.254 | 12.302 | 0.996× [0.990411, 1.002511] |
| Rastropy · general FITS | 8.852 | 8.807 | 1.007× [1.000996, 1.017161] |
| Rastropy · getdata default | 13.078 | 12.930 | 1.015× [1.009708, 1.021791] |
| Rastropy · unsigned | 6.190 | 6.139 | 1.003× [0.988239, 1.014210] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.387× [1.379574, 1.392736] | Faster | No |
| Astropy | Rastropy · getdata default | 0.938× [0.933182, 0.943342] | Slower | No |
| Astropy | Rastropy · unsigned | 1.986× [1.966196, 2.008592] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.674× [0.671266, 0.680329] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.433× [1.416891, 1.444391] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 2.131× [2.111934, 2.143394] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 12.257 | 12.306 | 69.234 | 70.160 |
| Rastropy · general FITS | 8.852 | 8.810 | 91.992 | 91.188 |
| Rastropy · getdata default | 13.077 | 12.929 | 95.426 | 95.066 |
| Rastropy · unsigned | 6.193 | 6.142 | 92.215 | 92.316 |

## Read · M13 · include headers · 5 files · 5 planes

[Raw visits](repeat/m13_headers.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 11.855 | 11.565 | 1.028× [1.021553, 1.033304] |
| Rastropy · general FITS | 7.784 | 7.814 | 0.996× [0.987026, 1.003182] |
| Rastropy · getdata default | 12.267 | 12.246 | 1.002× [0.995264, 1.009499] |
| Rastropy · unsigned | 5.215 | 5.245 | 0.997× [0.992042, 1.003370] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.508× [1.498877, 1.520044] | Faster | No |
| Astropy | Rastropy · getdata default | 0.965× [0.959451, 0.970356] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 2.258× [2.230623, 2.281735] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.637× [0.632657, 0.642178] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.498× [1.485810, 1.504866] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 2.339× [2.318916, 2.358916] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 11.848 | 11.569 | 69.504 | 69.625 |
| Rastropy · general FITS | 7.786 | 7.816 | 94.934 | 95.160 |
| Rastropy · getdata default | 12.259 | 12.245 | 95.242 | 95.258 |
| Rastropy · unsigned | 5.219 | 5.249 | 95.215 | 95.191 |

## Write sum · M13 · sum and save · 5 files · 5 planes

[Raw visits](repeat/stack.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 29.398 | 29.319 | 0.999× [0.992114, 1.010584] |
| Rastropy · general FITS | 27.656 | 26.385 | 1.052× [1.044259, 1.057508] |
| Rastropy · getdata default | 31.682 | 31.835 | 1.001× [0.993788, 1.004956] |
| Rastropy · unsigned | 24.753 | 24.785 | 1.001× [0.994919, 1.007624] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | 0.925× [0.921671, 0.930980] | Slower | No |
| Astropy | Rastropy · unsigned | 1.187× [1.178728, 1.192907] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | 1.282× [1.273123, 1.290942] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 29.403 | 29.324 | 78.797 | 77.512 |
| Rastropy · general FITS | 27.655 | 26.390 | 103.242 | 103.238 |
| Rastropy · getdata default | 31.667 | 31.803 | 103.609 | 103.398 |
| Rastropy · unsigned | 24.757 | 24.785 | 103.590 | 103.562 |

## Read · JWST · read 15 DQ arrays · 15 files · 15 planes

[Raw visits](repeat/jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 29.984 | 30.203 | 0.991× [0.987609, 0.995657] |
| Rastropy · general FITS | 25.640 | 25.656 | 0.999× [0.995445, 1.002747] |
| Rastropy · getdata default | 33.720 | 33.857 | 0.994× [0.990039, 0.998599] |
| Rastropy · unsigned | 4.739 | 4.737 | 0.993× [0.987024, 1.003526] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.169× [1.165949, 1.175000] | Faster | No |
| Astropy | Rastropy · getdata default | 0.889× [0.885265, 0.890856] | Slower | No |
| Astropy | Rastropy · unsigned | 6.344× [6.312085, 6.367980] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.760× [0.756581, 0.762020] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 5.419× [5.388577, 5.444479] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 7.136× [7.093346, 7.161972] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 29.983 | 30.207 | 64.480 | 65.074 |
| Rastropy · general FITS | 25.634 | 25.660 | 90.156 | 90.879 |
| Rastropy · getdata default | 33.720 | 33.855 | 90.906 | 91.008 |
| Rastropy · unsigned | 4.742 | 4.737 | 90.750 | 90.777 |

## Read · JWST · disable mapping · 15 files · 15 planes

[Raw visits](repeat/jwst_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 30.464 | 29.997 | 1.010× [1.006899, 1.012868] |
| Rastropy · general FITS | 25.777 | 25.884 | 0.999× [0.994839, 1.001048] |
| Rastropy · getdata default | 33.901 | 33.416 | 1.016× [1.012964, 1.019719] |
| Rastropy · unsigned | 5.125 | 5.150 | 0.997× [0.991309, 1.007116] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.179× [1.173604, 1.183244] | Faster | No |
| Astropy | Rastropy · getdata default | 0.897× [0.893370, 0.902037] | Slower | No |
| Astropy | Rastropy · unsigned | 5.924× [5.904015, 5.949505] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.760× [0.758233, 0.764580] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 5.039× [5.018767, 5.057049] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 6.610× [6.580891, 6.636316] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 30.468 | 30.001 | 64.191 | 64.223 |
| Rastropy · general FITS | 25.773 | 25.888 | 90.594 | 90.594 |
| Rastropy · getdata default | 33.903 | 33.421 | 90.840 | 91.027 |
| Rastropy · unsigned | 5.128 | 5.154 | 90.629 | 90.305 |

## Read · JWST · include headers · 15 files · 15 planes

[Raw visits](repeat/jwst_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 31.074 | 31.052 | 1.000× [0.994927, 1.005676] |
| Rastropy · general FITS | 26.633 | 26.839 | 0.991× [0.986317, 1.000523] |
| Rastropy · getdata default | 34.346 | 34.721 | 0.987× [0.983635, 0.991613] |
| Rastropy · unsigned | 5.085 | 5.143 | 0.995× [0.984736, 1.000460] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.166× [1.161698, 1.172614] | Faster | No |
| Astropy | Rastropy · getdata default | 0.906× [0.902081, 0.909701] | Slower | No |
| Astropy | Rastropy · unsigned | 6.098× [6.065609, 6.138062] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.776× [0.773518, 0.779266] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 5.221× [5.204059, 5.238310] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 6.738× [6.697655, 6.764775] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 31.079 | 31.052 | 64.492 | 64.582 |
| Rastropy · general FITS | 26.633 | 26.844 | 90.672 | 90.094 |
| Rastropy · getdata default | 34.345 | 34.714 | 90.137 | 90.738 |
| Rastropy · unsigned | 5.088 | 5.144 | 89.930 | 90.785 |

## Count · JWST · count bad pixels · 15 files · 15 planes

[Raw visits](repeat/flags.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 30.869 | 31.248 | 0.988× [0.982881, 0.995636] |
| Rastropy · general FITS | 27.380 | 27.323 | 1.000× [0.994977, 1.006763] |
| Rastropy · getdata default | 34.099 | 34.710 | 0.982× [0.980392, 0.986361] |
| Rastropy · unsigned | 5.865 | 5.898 | 0.998× [0.988516, 1.003218] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.129× [1.122756, 1.137403] | Faster | No |
| Astropy | Rastropy · getdata default | 0.906× [0.902216, 0.910012] | Slower | No |
| Astropy | Rastropy · unsigned | 5.266× [5.235766, 5.294096] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.799× [0.797324, 0.804984] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 4.666× [4.615407, 4.706349] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 5.788× [5.768363, 5.868966] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 30.871 | 31.244 | 65.383 | 64.145 |
| Rastropy · general FITS | 27.379 | 27.327 | 90.688 | 90.609 |
| Rastropy · getdata default | 34.097 | 34.696 | 90.992 | 90.777 |
| Rastropy · unsigned | 5.868 | 5.901 | 90.777 | 90.668 |

## Five planes · JWST · read all five planes · 15 files · 75 planes

[Raw visits](repeat/jwst_five.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 125.419 | 124.664 | 1.005× [1.000959, 1.006826] |
| Rastropy · general FITS | 109.335 | 108.527 | 1.009× [1.005497, 1.012241] |
| Rastropy · getdata default | 41.550 | 41.767 | 0.995× [0.992623, 0.997936] |
| Rastropy · unsigned | 10.662 | 10.748 | 0.991× [0.985463, 0.998488] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.148× [1.143567, 1.151448] | Faster | No |
| Astropy | Rastropy · getdata default | 3.013× [3.002432, 3.020884] | Faster | No |
| Astropy | Rastropy · unsigned | 11.785× [11.710840, 11.807617] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 2.625× [2.621105, 2.632932] | Faster | No |
| Rastropy · general FITS | Rastropy · unsigned | 10.240× [10.215121, 10.292073] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 3.902× [3.888382, 3.916930] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 125.419 | 124.654 | 93.992 | 94.000 |
| Rastropy · general FITS | 109.330 | 108.528 | 119.168 | 119.238 |
| Rastropy · getdata default | 41.554 | 41.767 | 119.766 | 119.383 |
| Rastropy · unsigned | 10.666 | 10.752 | 119.355 | 119.438 |

## Read · Palomar · VV124 · 1 file · 1 plane

[Raw visits](repeat/vv124.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 9.616 | 9.628 | 1.001× [0.995934, 1.007306] |
| Rastropy · general FITS | 5.029 | 5.018 | 1.002× [0.995387, 1.007922] |
| Rastropy · getdata default | 10.177 | 10.194 | 0.997× [0.993296, 1.000383] |
| Rastropy · unsigned | 4.206 | 4.215 | 0.998× [0.990388, 1.001856] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.912× [1.904786, 1.926254] | Faster | No |
| Astropy | Rastropy · getdata default | 0.947× [0.941852, 0.954883] | Slower | No |
| Astropy | Rastropy · unsigned | 2.291× [2.273929, 2.302689] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.495× [0.492985, 0.497613] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.196× [1.190496, 1.203861] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 2.417× [2.410413, 2.438665] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 9.619 | 9.631 | 86.676 | 86.309 |
| Rastropy · general FITS | 5.032 | 5.021 | 110.516 | 110.617 |
| Rastropy · getdata default | 10.181 | 10.197 | 111.605 | 111.426 |
| Rastropy · unsigned | 4.209 | 4.218 | 111.254 | 111.402 |

## Read · Palomar · read six biases · 6 files · 6 planes

[Raw visits](repeat/bias6.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 66.648 | 66.636 | 1.001× [0.996131, 1.004568] |
| Rastropy · general FITS | 42.786 | 42.654 | 1.003× [0.999158, 1.006326] |
| Rastropy · getdata default | 69.314 | 69.326 | 0.998× [0.994473, 1.001621] |
| Rastropy · unsigned | 38.663 | 38.745 | 0.999× [0.992988, 1.002320] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.559× [1.555726, 1.567016] | Faster | No |
| Astropy | Rastropy · getdata default | 0.966× [0.962275, 0.967451] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.726× [1.718253, 1.732867] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.618× [0.614857, 0.620328] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.105× [1.100924, 1.108226] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.787× [1.780157, 1.795537] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 66.650 | 66.643 | 167.531 | 168.152 |
| Rastropy · general FITS | 42.786 | 42.659 | 192.543 | 192.633 |
| Rastropy · getdata default | 69.298 | 69.331 | 193.312 | 193.426 |
| Rastropy · unsigned | 38.668 | 38.751 | 193.453 | 193.273 |

## Read · Palomar · disable mapping · 6 files · 6 planes

[Raw visits](repeat/bias6_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 82.567 | 81.433 | 1.019× [1.014989, 1.025047] |
| Rastropy · general FITS | 51.757 | 51.554 | 1.003× [0.997652, 1.007264] |
| Rastropy · getdata default | 82.096 | 82.591 | 1.002× [0.993638, 1.011202] |
| Rastropy · unsigned | 47.671 | 47.528 | 0.998× [0.992973, 1.001238] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.604× [1.583613, 1.615962] | Faster | No |
| Astropy | Rastropy · getdata default | 1.006× [0.997129, 1.016787] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.741× [1.726146, 1.757380] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.629× [0.623044, 0.634102] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.084× [1.081086, 1.089399] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.727× [1.704996, 1.742966] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 82.565 | 81.438 | 167.637 | 167.586 |
| Rastropy · general FITS | 51.755 | 51.560 | 176.469 | 176.391 |
| Rastropy · getdata default | 82.097 | 82.597 | 193.258 | 193.367 |
| Rastropy · unsigned | 47.666 | 47.531 | 176.910 | 176.613 |

## Write mean · Palomar · mean and save · 6 files · 6 planes

[Raw visits](repeat/mean6.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 159.703 | 159.883 | 1.001× [0.997182, 1.004859] |
| Rastropy · general FITS | 130.659 | 131.262 | 0.993× [0.981908, 1.001959] |
| Rastropy · getdata default | 164.574 | 164.017 | 1.003× [0.993159, 1.006615] |
| Rastropy · unsigned | 128.191 | 127.088 | 1.008× [1.002888, 1.015375] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.227× [1.217822, 1.238396] | Faster | No |
| Astropy | Rastropy · getdata default | 0.975× [0.969416, 0.982317] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.251× [1.240464, 1.255913] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.797× [0.792092, 0.800179] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.017× [1.008879, 1.022329] | Inconclusive | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.278× [1.269730, 1.288742] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 159.694 | 159.886 | 167.645 | 168.270 |
| Rastropy · general FITS | 130.608 | 131.243 | 192.977 | 193.020 |
| Rastropy · getdata default | 164.552 | 164.014 | 193.516 | 193.480 |
| Rastropy · unsigned | 128.172 | 127.068 | 193.469 | 193.199 |

## Read · Palomar · read 24 frames · 24 files · 24 planes

[Raw visits](repeat/all24.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 266.742 | 265.581 | 1.000× [0.996113, 1.003009] |
| Rastropy · general FITS | 169.149 | 168.988 | 1.000× [0.995954, 1.004501] |
| Rastropy · getdata default | 274.251 | 276.512 | 0.993× [0.989484, 0.997384] |
| Rastropy · unsigned | 153.856 | 152.969 | 1.003× [1.000983, 1.009157] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.573× [1.566047, 1.579765] | Faster | No |
| Astropy | Rastropy · getdata default | 0.968× [0.964517, 0.971108] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.725× [1.714717, 1.734924] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.614× [0.612812, 0.617883] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.097× [1.094170, 1.099338] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.783× [1.777765, 1.791529] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 266.731 | 265.552 | 463.348 | 463.141 |
| Rastropy · general FITS | 169.100 | 168.951 | 487.789 | 487.953 |
| Rastropy · getdata default | 274.220 | 276.509 | 488.074 | 488.000 |
| Rastropy · unsigned | 153.850 | 152.959 | 488.047 | 487.535 |

## Read · Palomar · 24 without mapping · 24 files · 24 planes

[Raw visits](repeat/all24_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 330.972 | 322.627 | 1.021× [1.012062, 1.030328] |
| Rastropy · general FITS | 206.225 | 207.273 | 1.000× [0.992539, 1.004549] |
| Rastropy · getdata default | 330.195 | 329.256 | 1.002× [0.993298, 1.012155] |
| Rastropy · unsigned | 190.576 | 190.783 | 0.999× [0.993845, 1.000914] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.595× [1.580791, 1.601838] | Faster | No |
| Astropy | Rastropy · getdata default | 0.997× [0.991670, 1.006136] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.727× [1.719065, 1.742905] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.625× [0.620416, 0.631006] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.083× [1.080053, 1.089206] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.727× [1.709947, 1.743605] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 330.932 | 322.627 | 463.531 | 463.422 |
| Rastropy · general FITS | 206.189 | 207.257 | 470.797 | 471.230 |
| Rastropy · getdata default | 330.148 | 329.170 | 488.094 | 487.969 |
| Rastropy · unsigned | 190.546 | 190.779 | 471.434 | 471.797 |

## Inspect · Palomar · inspect levels · 24 files · 24 planes

[Raw visits](repeat/qc24.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 359.352 | 361.815 | 0.992× [0.987436, 0.996131] |
| Rastropy · general FITS | 251.582 | 248.388 | 1.005× [0.995368, 1.016345] |
| Rastropy · getdata default | 371.531 | 372.812 | 0.996× [0.987473, 1.001691] |
| Rastropy · unsigned | 233.379 | 232.028 | 0.999× [0.995275, 1.005212] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.433× [1.419711, 1.443363] | Faster | No |
| Astropy | Rastropy · getdata default | 0.967× [0.964984, 0.977371] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.542× [1.530984, 1.551729] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.675× [0.672632, 0.682675] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.074× [1.069326, 1.081221] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.598× [1.580857, 1.606868] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 359.311 | 361.761 | 103.168 | 102.863 |
| Rastropy · general FITS | 251.585 | 248.342 | 127.672 | 127.508 |
| Rastropy · getdata default | 371.507 | 372.729 | 127.867 | 127.906 |
| Rastropy · unsigned | 233.358 | 232.030 | 127.297 | 128.035 |

[Binary and record identifiers](repeat/pins.json) · [Verification](verify.py)
· [Examples](../../../examples/unsigned_fits.py)

The files are warm and local. All approaches select the same extensions
in the same order. Each exported file or returned collection matches
the pinned [reference](reference.json). These results add no vote
to the [project comparison](../../workflow-timings.md).
