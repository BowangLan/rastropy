# Opening once and reading images separately

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/cca6ec303b5d3ecdd47054d07f867461a6f03b2f) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50626176609)

Each row times one complete task with the stated number of files.
**Open** uses one `fits.open` per file. **Getdata** uses one
`fits.getdata` per requested plane. Compare the first and third methods
for the `accelerate_fits_open()` speedup and the fourth and fifth for
`accelerate_fits_getdata()`. The second uses `accelerate_fits()` with
`fits.open`. Other comparisons may change the access pattern.

Mapped reads may defer pixel access. The JWST five-plane task includes
converting the quality data, and the TESS copy reads all science pixels.
Both specialized scopes delegate the M13 conversions. The cutout and sum
include writing and closing the output FITS file.

Host · INTEL(R) XEON(R) PLATINUM 8573C · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 50 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the five approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Map · Horsehead · primary image · 1 file · 1 plane

[Raw visits](horse.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 0.868 | 0.877 | 0.991× [0.983300, 0.997870] |
| Rastropy · open with general FITS | 0.972 | 0.973 | 1.001× [0.992353, 1.006793] |
| Rastropy · open | 0.676 | 0.683 | 0.994× [0.986339, 1.001439] |
| Astropy · getdata | 0.890 | 0.891 | 1.000× [0.993163, 1.007358] |
| Rastropy · getdata | 0.235 | 0.235 | 1.001× [0.984222, 1.016135] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.895× [0.887973, 0.901236] | Slower | No |
| Astropy · open | Rastropy · open | 1.279× [1.272633, 1.286665] | Faster | No |
| Astropy · open | Astropy · getdata | 0.975× [0.968859, 0.981401] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 3.699× [3.612849, 3.750217] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.435× [1.419215, 1.448654] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 1.096× [1.085839, 1.099970] | Faster | No |
| Rastropy · open with general FITS | Rastropy · getdata | 4.161× [4.123247, 4.190654] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.758× [0.754806, 0.762874] | Slower | No |
| Rastropy · open | Rastropy · getdata | 2.892× [2.844834, 2.932071] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 3.788× [3.738562, 3.834066] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 0.870 | 0.879 | 63.078 | 63.035 |
| Rastropy · open with general FITS | 0.973 | 0.974 | 90.031 | 90.227 |
| Rastropy · open | 0.678 | 0.685 | 89.520 | 89.621 |
| Astropy · getdata | 0.891 | 0.892 | 62.152 | 62.137 |
| Rastropy · getdata | 0.236 | 0.237 | 90.059 | 89.438 |

## Map · Hubble · first science image · 2 files · 2 planes

[Raw visits](hst_first.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 2.699 | 2.718 | 0.995× [0.992666, 1.000858] |
| Rastropy · open with general FITS | 2.516 | 2.506 | 1.003× [0.998225, 1.009399] |
| Rastropy · open | 1.572 | 1.580 | 0.995× [0.991383, 0.999512] |
| Astropy · getdata | 2.611 | 2.630 | 0.989× [0.987102, 0.992586] |
| Rastropy · getdata | 0.441 | 0.446 | 0.981× [0.975440, 1.003812] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.073× [1.069511, 1.079020] | Faster | No |
| Astropy · open | Rastropy · open | 1.724× [1.713743, 1.729356] | Faster | No |
| Astropy · open | Astropy · getdata | 1.035× [1.030553, 1.041658] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 6.133× [6.106842, 6.179629] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.605× [1.594750, 1.611371] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.966× [0.958888, 0.968294] | Inconclusive | No |
| Rastropy · open with general FITS | Rastropy · getdata | 5.713× [5.659525, 5.744904] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.603× [0.599163, 0.605874] | Slower | No |
| Rastropy · open | Rastropy · getdata | 3.563× [3.530318, 3.588226] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 5.937× [5.863141, 5.989892] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 2.701 | 2.720 | 89.148 | 88.105 |
| Rastropy · open with general FITS | 2.519 | 2.507 | 116.566 | 116.531 |
| Rastropy · open | 1.574 | 1.582 | 115.727 | 116.555 |
| Astropy · getdata | 2.614 | 2.632 | 89.082 | 89.141 |
| Rastropy · getdata | 0.443 | 0.449 | 115.945 | 115.871 |

## Map · Hubble · both chips · 1 file · 2 planes

[Raw visits](chips.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 2.415 | 2.418 | 1.001× [0.996417, 1.003966] |
| Rastropy · open with general FITS | 2.501 | 2.465 | 1.014× [1.009695, 1.019431] |
| Rastropy · open | 1.231 | 1.233 | 0.996× [0.989427, 1.002958] |
| Astropy · getdata | 3.633 | 3.645 | 0.995× [0.991108, 1.000917] |
| Rastropy · getdata | 0.502 | 0.507 | 0.985× [0.979003, 1.000643] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.966× [0.958707, 0.971522] | Inconclusive | No |
| Astropy · open | Rastropy · open | 1.962× [1.954602, 1.975266] | Faster | No |
| Astropy · open | Astropy · getdata | 0.665× [0.660868, 0.668360] | Slower | No |
| Astropy · open | Rastropy · getdata | 4.811× [4.780884, 4.857242] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 2.037× [2.021796, 2.048035] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.689× [0.685269, 0.691310] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 4.998× [4.955865, 5.060051] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.338× [0.336950, 0.340135] | Slower | No |
| Rastropy · open | Rastropy · getdata | 2.454× [2.433650, 2.486039] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 7.255× [7.203720, 7.317574] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 2.417 | 2.419 | 117.242 | 117.109 |
| Rastropy · open with general FITS | 2.503 | 2.467 | 144.598 | 143.863 |
| Rastropy · open | 1.233 | 1.235 | 144.027 | 144.078 |
| Astropy · getdata | 3.636 | 3.648 | 116.199 | 116.203 |
| Rastropy · getdata | 0.504 | 0.508 | 144.039 | 143.902 |

## Map · Hubble · six planes · 1 file · 6 planes

[Raw visits](wfc.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 2.983 | 2.962 | 1.004× [1.000605, 1.008551] |
| Rastropy · open with general FITS | 3.171 | 3.161 | 1.003× [0.998303, 1.007071] |
| Rastropy · open | 1.409 | 1.412 | 0.998× [0.991809, 1.001817] |
| Astropy · getdata | 11.904 | 11.896 | 1.001× [0.997870, 1.003844] |
| Rastropy · getdata | 1.036 | 1.051 | 0.992× [0.979897, 0.996329] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.940× [0.937273, 0.944648] | Slower | No |
| Astropy · open | Rastropy · open | 2.119× [2.110559, 2.124398] | Faster | No |
| Astropy · open | Astropy · getdata | 0.251× [0.249331, 0.251622] | Slower | No |
| Astropy · open | Rastropy · getdata | 2.880× [2.865262, 2.895487] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 2.251× [2.242526, 2.266427] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.266× [0.264930, 0.267928] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 3.055× [3.040639, 3.076277] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.118× [0.117704, 0.118630] | Slower | No |
| Rastropy · open | Rastropy · getdata | 1.361× [1.351987, 1.374359] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 11.509× [11.444501, 11.542826] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 2.986 | 2.965 | 212.234 | 212.148 |
| Rastropy · open with general FITS | 3.174 | 3.163 | 240.520 | 240.516 |
| Rastropy · open | 1.411 | 1.414 | 239.832 | 239.234 |
| Astropy · getdata | 11.906 | 11.899 | 213.363 | 213.262 |
| Rastropy · getdata | 1.038 | 1.053 | 240.012 | 241.008 |

## Map · JWST · science · 15 files · 15 planes

[Raw visits](jwst_first.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 15.854 | 16.107 | 0.984× [0.981261, 0.987679] |
| Rastropy · open with general FITS | 12.664 | 12.704 | 0.997× [0.993631, 1.001933] |
| Rastropy · open | 7.256 | 7.212 | 1.004× [0.999327, 1.008994] |
| Astropy · getdata | 15.889 | 15.894 | 1.001× [0.997548, 1.004570] |
| Rastropy · getdata | 1.384 | 1.367 | 1.014× [0.999356, 1.019251] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.252× [1.248144, 1.256471] | Faster | No |
| Astropy · open | Rastropy · open | 2.185× [2.173905, 2.196364] | Faster | No |
| Astropy · open | Astropy · getdata | 0.998× [0.992196, 1.002410] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 11.481× [11.362152, 11.542208] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.746× [1.736183, 1.753790] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.796× [0.791999, 0.799305] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 9.187× [9.112005, 9.231145] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.458× [0.455335, 0.459725] | Slower | No |
| Rastropy · open | Rastropy · getdata | 5.260× [5.209885, 5.325327] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 11.452× [11.392660, 11.638412] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 15.856 | 16.109 | 62.176 | 62.977 |
| Rastropy · open with general FITS | 12.666 | 12.707 | 89.559 | 90.172 |
| Rastropy · open | 7.258 | 7.214 | 90.250 | 89.398 |
| Astropy · getdata | 15.892 | 15.896 | 63.148 | 62.945 |
| Rastropy · getdata | 1.386 | 1.369 | 89.441 | 88.977 |

## Map · JWST · science and error · 15 files · 30 planes

[Raw visits](jwst_pair.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 19.436 | 19.314 | 1.007× [1.003921, 1.012694] |
| Rastropy · open with general FITS | 16.881 | 17.059 | 0.990× [0.985729, 0.993101] |
| Rastropy · open | 8.375 | 8.489 | 0.988× [0.980561, 0.994779] |
| Astropy · getdata | 35.144 | 34.640 | 1.014× [1.010888, 1.018447] |
| Rastropy · getdata | 2.588 | 2.583 | 1.002× [0.995900, 1.005385] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.153× [1.146422, 1.159078] | Faster | No |
| Astropy · open | Rastropy · open | 2.326× [2.315369, 2.338742] | Faster | No |
| Astropy · open | Astropy · getdata | 0.554× [0.551154, 0.555525] | Slower | No |
| Astropy · open | Rastropy · getdata | 7.512× [7.474588, 7.542523] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 2.015× [2.009842, 2.024803] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.479× [0.478612, 0.482255] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 6.511× [6.494178, 6.544099] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.238× [0.236758, 0.238727] | Slower | No |
| Rastropy · open | Rastropy · getdata | 3.240× [3.225917, 3.255520] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 13.583× [13.489364, 13.657754] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 19.439 | 19.312 | 68.883 | 68.859 |
| Rastropy · open with general FITS | 16.881 | 17.059 | 95.395 | 96.137 |
| Rastropy · open | 8.377 | 8.492 | 95.922 | 96.445 |
| Astropy · getdata | 35.145 | 34.643 | 68.953 | 68.969 |
| Rastropy · getdata | 2.590 | 2.585 | 96.820 | 97.504 |

## Map and convert · JWST · all five planes · 15 files · 75 planes

[Raw visits](jwst_five.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 35.267 | 35.382 | 0.997× [0.995167, 0.998890] |
| Rastropy · open with general FITS | 32.586 | 32.752 | 0.996× [0.991086, 0.999229] |
| Rastropy · open | 16.169 | 16.021 | 1.004× [1.000505, 1.009491] |
| Astropy · getdata | 119.231 | 117.979 | 1.005× [1.002287, 1.008231] |
| Rastropy · getdata | 38.796 | 38.987 | 0.994× [0.990860, 0.996529] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.084× [1.079977, 1.085702] | Faster | No |
| Astropy · open | Rastropy · open | 2.187× [2.175724, 2.198165] | Faster | No |
| Astropy · open | Astropy · getdata | 0.296× [0.295436, 0.297725] | Slower | No |
| Astropy · open | Rastropy · getdata | 0.909× [0.907201, 0.914160] | Slower | No |
| Rastropy · open with general FITS | Rastropy · open | 2.018× [2.011995, 2.033555] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.274× [0.272846, 0.275294] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 0.841× [0.837956, 0.844156] | Slower | No |
| Rastropy · open | Astropy · getdata | 0.136× [0.135262, 0.135945] | Slower | No |
| Rastropy · open | Rastropy · getdata | 0.416× [0.414170, 0.418988] | Slower | No |
| Astropy · getdata | Rastropy · getdata | 3.071× [3.060863, 3.080595] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 35.267 | 35.381 | 100.043 | 100.020 |
| Rastropy · open with general FITS | 32.588 | 32.755 | 123.141 | 123.980 |
| Rastropy · open | 16.172 | 16.024 | 123.918 | 123.949 |
| Astropy · getdata | 119.210 | 117.980 | 95.410 | 94.363 |
| Rastropy · getdata | 38.799 | 38.990 | 119.289 | 119.262 |

## Map · JWST · image and header · 15 files · 15 planes

[Raw visits](jwst_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 17.921 | 18.213 | 0.984× [0.981135, 0.989110] |
| Rastropy · open with general FITS | 14.260 | 14.296 | 0.997× [0.991300, 1.004205] |
| Rastropy · open | 8.986 | 8.883 | 1.012× [1.003490, 1.016191] |
| Astropy · getdata | 18.372 | 18.075 | 1.019× [1.008748, 1.023801] |
| Rastropy · getdata | 2.324 | 2.324 | 1.002× [0.995500, 1.015387] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.259× [1.252359, 1.264660] | Faster | No |
| Astropy · open | Rastropy · open | 1.998× [1.988627, 2.003782] | Faster | No |
| Astropy · open | Astropy · getdata | 0.977× [0.974148, 0.981169] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 7.728× [7.643809, 7.767290] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.588× [1.578673, 1.597103] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.776× [0.770953, 0.777983] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 6.144× [6.095245, 6.168147] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.488× [0.487059, 0.491141] | Slower | No |
| Rastropy · open | Rastropy · getdata | 3.863× [3.836851, 3.895836] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 7.890× [7.842468, 7.998643] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 17.924 | 18.214 | 62.160 | 63.062 |
| Rastropy · open with general FITS | 14.262 | 14.298 | 89.598 | 90.012 |
| Rastropy · open | 8.988 | 8.886 | 90.266 | 89.406 |
| Astropy · getdata | 18.375 | 18.070 | 63.066 | 62.195 |
| Rastropy · getdata | 2.326 | 2.326 | 89.477 | 88.719 |

## Map · TESS · science · 10 files · 10 planes

[Raw visits](tess_first.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 7.352 | 7.278 | 1.009× [1.006616, 1.012894] |
| Rastropy · open with general FITS | 8.077 | 7.982 | 1.010× [1.006976, 1.014114] |
| Rastropy · open | 3.487 | 3.454 | 1.003× [0.997214, 1.009365] |
| Astropy · getdata | 7.330 | 7.466 | 0.985× [0.979521, 0.989003] |
| Rastropy · getdata | 0.977 | 0.967 | 1.009× [0.994403, 1.027780] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.910× [0.904884, 0.916270] | Slower | No |
| Astropy · open | Rastropy · open | 2.112× [2.099588, 2.125723] | Faster | No |
| Astropy · open | Astropy · getdata | 1.004× [1.000733, 1.007936] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 7.553× [7.469320, 7.630580] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 2.316× [2.302126, 2.339244] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 1.099× [1.094832, 1.105984] | Faster | No |
| Rastropy · open with general FITS | Rastropy · getdata | 8.321× [8.214286, 8.404499] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.473× [0.470783, 0.480217] | Slower | No |
| Rastropy · open | Rastropy · getdata | 3.562× [3.529596, 3.620287] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 7.532× [7.442883, 7.566630] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 7.353 | 7.280 | 222.980 | 222.020 |
| Rastropy · open with general FITS | 8.082 | 7.984 | 250.309 | 249.738 |
| Rastropy · open | 3.489 | 3.457 | 250.586 | 249.957 |
| Astropy · getdata | 7.332 | 7.468 | 223.035 | 222.039 |
| Rastropy · getdata | 0.979 | 0.969 | 249.766 | 249.648 |

## Map · TESS · image and header · 10 files · 10 planes

[Raw visits](tess_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 11.372 | 11.665 | 0.973× [0.970014, 0.976014] |
| Rastropy · open with general FITS | 10.121 | 10.078 | 1.005× [0.999112, 1.009161] |
| Rastropy · open | 5.787 | 5.757 | 1.007× [1.004754, 1.011121] |
| Astropy · getdata | 11.823 | 11.812 | 1.002× [0.997852, 1.008665] |
| Rastropy · getdata | 2.671 | 2.666 | 0.998× [0.994261, 1.006680] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.127× [1.122433, 1.130377] | Faster | No |
| Astropy · open | Rastropy · open | 1.967× [1.955239, 1.976777] | Faster | No |
| Astropy · open | Astropy · getdata | 0.960× [0.957155, 0.963211] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 4.261× [4.235980, 4.275583] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.748× [1.739177, 1.756780] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.855× [0.849335, 0.857875] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 3.786× [3.765158, 3.806394] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.488× [0.486419, 0.489899] | Slower | No |
| Rastropy · open | Rastropy · getdata | 2.171× [2.160809, 2.179552] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 4.434× [4.414957, 4.452313] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 11.375 | 11.668 | 223.070 | 223.059 |
| Rastropy · open with general FITS | 10.123 | 10.081 | 250.320 | 249.734 |
| Rastropy · open | 5.789 | 5.759 | 249.992 | 249.734 |
| Astropy · getdata | 11.826 | 11.810 | 222.992 | 221.965 |
| Rastropy · getdata | 2.674 | 2.669 | 249.699 | 249.074 |

## Copy · TESS · copy all pixels · 10 files · 10 planes

[Raw visits](tess_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 53.814 | 53.427 | 1.009× [1.006541, 1.010931] |
| Rastropy · open with general FITS | 54.494 | 54.996 | 0.990× [0.988006, 0.993580] |
| Rastropy · open | 49.505 | 49.607 | 0.998× [0.995428, 1.002213] |
| Astropy · getdata | 53.989 | 53.574 | 1.009× [1.006559, 1.010852] |
| Rastropy · getdata | 46.248 | 46.716 | 0.989× [0.986609, 0.991231] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.988× [0.984565, 0.990144] | Inconclusive | No |
| Astropy · open | Rastropy · open | 1.087× [1.083629, 1.089640] | Faster | No |
| Astropy · open | Astropy · getdata | 0.998× [0.994803, 1.000753] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 1.165× [1.159896, 1.167908] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.098× [1.096340, 1.100654] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 1.009× [1.007014, 1.011499] | Inconclusive | No |
| Rastropy · open with general FITS | Rastropy · getdata | 1.178× [1.174936, 1.182601] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.919× [0.914626, 0.920749] | Slower | No |
| Rastropy · open | Rastropy · getdata | 1.071× [1.067680, 1.074905] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 1.166× [1.163194, 1.172038] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 53.817 | 53.427 | 221.211 | 221.262 |
| Rastropy · open with general FITS | 54.499 | 54.995 | 248.742 | 249.688 |
| Rastropy · open | 49.510 | 49.606 | 249.172 | 249.258 |
| Astropy · getdata | 53.993 | 53.579 | 221.301 | 222.172 |
| Rastropy · getdata | 46.246 | 46.711 | 249.797 | 249.125 |

## Count · Hubble · count flags · 2 files · 2 planes

[Raw visits](flags.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 9.417 | 9.560 | 0.986× [0.978185, 0.989670] |
| Rastropy · open with general FITS | 9.568 | 9.458 | 1.014× [1.007060, 1.017541] |
| Rastropy · open | 7.852 | 7.852 | 1.004× [0.999244, 1.008732] |
| Astropy · getdata | 9.608 | 9.486 | 1.011× [1.003340, 1.020570] |
| Rastropy · getdata | 6.438 | 6.395 | 1.002× [0.997879, 1.011819] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.986× [0.975770, 0.994390] | Inconclusive | No |
| Astropy · open | Rastropy · open | 1.197× [1.190079, 1.200925] | Faster | No |
| Astropy · open | Astropy · getdata | 0.980× [0.975243, 0.988340] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 1.464× [1.455062, 1.478853] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.210× [1.196672, 1.218667] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.994× [0.987106, 1.001871] | Inconclusive | No |
| Rastropy · open with general FITS | Rastropy · getdata | 1.482× [1.475829, 1.491030] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.819× [0.813410, 0.826374] | Slower | No |
| Rastropy · open | Rastropy · getdata | 1.227× [1.220227, 1.236259] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 1.495× [1.489592, 1.506940] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 9.419 | 9.563 | 89.121 | 89.047 |
| Rastropy · open with general FITS | 9.571 | 9.461 | 114.512 | 114.344 |
| Rastropy · open | 7.855 | 7.854 | 114.586 | 114.508 |
| Astropy · getdata | 9.609 | 9.488 | 89.078 | 89.055 |
| Rastropy · getdata | 6.441 | 6.397 | 113.914 | 114.660 |

## Cut out · TESS · write a cutout cube · 10 files · 10 planes

[Raw visits](crop.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 8.717 | 8.742 | 0.996× [0.990284, 0.999407] |
| Rastropy · open with general FITS | 9.596 | 9.383 | 1.023× [1.016295, 1.027982] |
| Rastropy · open | 4.996 | 5.021 | 0.996× [0.993652, 0.999925] |
| Astropy · getdata | 8.729 | 8.741 | 0.999× [0.993273, 1.001970] |
| Rastropy · getdata | 2.485 | 2.461 | 1.006× [0.998939, 1.016011] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 0.908× [0.904526, 0.912189] | Slower | No |
| Astropy · open | Rastropy · open | 1.745× [1.736481, 1.753957] | Faster | No |
| Astropy · open | Astropy · getdata | 0.998× [0.993624, 1.003651] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 3.506× [3.490470, 3.525776] | Faster | No |
| Rastropy · open with general FITS | Rastropy · open | 1.922× [1.912728, 1.934150] | Faster | No |
| Rastropy · open with general FITS | Astropy · getdata | 1.096× [1.093588, 1.103700] | Faster | No |
| Rastropy · open with general FITS | Rastropy · getdata | 3.865× [3.832317, 3.887918] | Faster | No |
| Rastropy · open | Astropy · getdata | 0.573× [0.568681, 0.576036] | Slower | No |
| Rastropy · open | Rastropy · getdata | 2.002× [1.991962, 2.023364] | Faster | No |
| Astropy · getdata | Rastropy · getdata | 3.514× [3.481108, 3.538896] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 8.719 | 8.745 | 62.113 | 62.074 |
| Rastropy · open with general FITS | 9.598 | 9.386 | 90.262 | 90.219 |
| Rastropy · open | 4.998 | 5.023 | 88.859 | 89.000 |
| Astropy · getdata | 8.729 | 8.744 | 62.141 | 62.090 |
| Rastropy · getdata | 2.487 | 2.463 | 90.367 | 89.496 |

## Convert · M13 · convert five images · 5 files · 5 planes

[Raw visits](m13.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 10.859 | 10.998 | 0.990× [0.984599, 0.993298] |
| Rastropy · open with general FITS | 7.164 | 7.148 | 1.003× [0.996526, 1.009432] |
| Rastropy · open | 12.206 | 12.186 | 1.002× [0.999172, 1.005361] |
| Astropy · getdata | 10.988 | 10.996 | 0.997× [0.995012, 1.000340] |
| Rastropy · getdata | 11.780 | 11.760 | 1.004× [0.999678, 1.008826] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | 1.517× [1.507107, 1.526582] | Faster | No |
| Astropy · open | Rastropy · open | 0.891× [0.887371, 0.893749] | Slower | No |
| Astropy · open | Astropy · getdata | 0.991× [0.987891, 0.996269] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 0.921× [0.918317, 0.922614] | Slower | No |
| Rastropy · open with general FITS | Rastropy · open | 0.586× [0.581981, 0.588792] | Slower | No |
| Rastropy · open with general FITS | Astropy · getdata | 0.652× [0.648838, 0.655246] | Slower | No |
| Rastropy · open with general FITS | Rastropy · getdata | 0.606× [0.603216, 0.609567] | Slower | No |
| Rastropy · open | Astropy · getdata | 1.115× [1.110795, 1.117697] | Faster | No |
| Rastropy · open | Rastropy · getdata | 1.032× [1.029709, 1.036613] | Inconclusive | No |
| Astropy · getdata | Rastropy · getdata | 0.929× [0.925766, 0.934271] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 10.857 | 11.001 | 69.570 | 69.578 |
| Rastropy · open with general FITS | 7.166 | 7.148 | 94.332 | 94.180 |
| Rastropy · open | 12.209 | 12.188 | 94.418 | 94.402 |
| Astropy · getdata | 10.986 | 10.993 | 69.492 | 69.598 |
| Rastropy · getdata | 11.780 | 11.763 | 95.094 | 94.363 |

## Add · M13 · add and write · 5 files · 5 planes

[Raw visits](stack.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · open | 26.249 | 26.411 | 0.995× [0.984542, 1.001634] |
| Rastropy · open with general FITS | 23.843 | 22.639 | 1.055× [1.049230, 1.056977] |
| Rastropy · open | 26.930 | 28.155 | 0.956× [0.949486, 0.962004] |
| Astropy · getdata | 26.378 | 26.378 | 0.998× [0.992169, 1.002561] |
| Rastropy · getdata | 26.477 | 27.607 | 0.960× [0.951347, 0.966812] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · open | Rastropy · open with general FITS | Withheld | Unstable | — |
| Astropy · open | Rastropy · open | Withheld | Unstable | — |
| Astropy · open | Astropy · getdata | 0.997× [0.989359, 1.002981] | Inconclusive | No |
| Astropy · open | Rastropy · getdata | 0.991× [0.984306, 0.999059] | Inconclusive | No |
| Rastropy · open with general FITS | Rastropy · open | Withheld | Unstable | — |
| Rastropy · open with general FITS | Astropy · getdata | Withheld | Unstable | — |
| Rastropy · open with general FITS | Rastropy · getdata | Withheld | Unstable | — |
| Rastropy · open | Astropy · getdata | Withheld | Unstable | — |
| Rastropy · open | Rastropy · getdata | Withheld | Unstable | — |
| Astropy · getdata | Rastropy · getdata | 0.997× [0.991118, 1.001404] | Inconclusive | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · open | 26.252 | 26.415 | 78.023 | 78.016 |
| Rastropy · open with general FITS | 23.843 | 22.643 | 102.590 | 102.758 |
| Rastropy · open | 26.933 | 28.158 | 102.652 | 103.316 |
| Astropy · getdata | 26.381 | 26.382 | 78.820 | 77.961 |
| Rastropy · getdata | 26.480 | 27.610 | 102.512 | 103.379 |

[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Example](../../../examples/fits_open_images.py)

The files are warm and local. All approaches select the same extensions
in the same order. Opening once and reading separately can have different
mapping lifetimes. Each is checked against its own reference.
These results add no vote to the
[project comparison](../../workflow-timings.md).
