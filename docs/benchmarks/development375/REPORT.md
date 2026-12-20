# Timing ZScale and FITS previews

[Protocol](METHOD.md) · [Measured source](https://github.com/BowangLan/rastropy/tree/040e7b89cf225d536b757264ea06b2617e8c58ef) ·
[Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50630775867) · [Verification](verify.py)

Host · AMD EPYC 9V74 80-Core Processor · one logical CPU · Linux x86-64 · CPython
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Pillow 13.0.0 · Rust release.

Compare the same calls in one round. Ratios above one favor the second
method. Numbers in brackets are 95% bootstrap intervals. A ratio is withheld
when either repeat interval leaves 0.95–1.05. A gain needs a median above
1.05 and a lower bound above one. For a slowdown the median must fall below
0.95 and the upper bound below one. Count 100× only if the lower bound
reaches 100. Peak RSS includes setup, validation and imports.

The NumPy slice is a separate algorithm control. FITS alone changes reads
with ordinary ZScale. ZScale alone changes sample selection with ordinary
FITS reads. The combination uses both scopes. All scopes enter and exit
inside the timer. The mixed set has a deliberately extreme shared range.

## In memory · Horsehead Nebula

[Raw visits](horse.json) · 48 rounds · Calls per visit 16 · Ranges per call 1 · 795,663 valid of 795,663 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 1.093 | 1.094 | 1.000× [0.998318, 1.002685] |
| Astropy + NumPy slice | 0.708 | 0.718 | 0.984× [0.979636, 0.989367] |
| Rastropy · ZScale | 0.842 | 0.845 | 0.995× [0.990525, 0.998720] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 1.543× [1.538442, 1.545700] | Faster | No |
| Astropy | Rastropy · ZScale | 1.301× [1.296695, 1.306048] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.841× [0.838629, 0.845653] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 1.094 | 1.096 | 85.602 | 86.023 |
| Astropy + NumPy slice | 0.710 | 0.720 | 85.555 | 85.262 |
| Rastropy · ZScale | 0.844 | 0.847 | 87.973 | 88.137 |

## In memory · VV124 science exposure

[Raw visits](vv124.json) · 48 rounds · Calls per visit 4 · Ranges per call 1 · 8,586,240 valid of 8,586,240 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 4.577 | 4.596 | 0.996× [0.993815, 0.998891] |
| Astropy + NumPy slice | 0.782 | 0.786 | 0.998× [0.991594, 1.001766] |
| Rastropy · ZScale | 0.921 | 0.921 | 0.997× [0.994414, 1.002928] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 5.861× [5.840968, 5.877640] | Faster | No |
| Astropy | Rastropy · ZScale | 4.976× [4.958345, 4.990630] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.851× [0.846042, 0.856361] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 4.581 | 4.600 | 118.297 | 118.230 |
| Astropy + NumPy slice | 0.785 | 0.788 | 107.246 | 106.387 |
| Rastropy · ZScale | 0.923 | 0.924 | 108.449 | 109.031 |

## In memory · Three g-band flats

[Raw visits](flat3.json) · 48 rounds · Calls per visit 1 · Ranges per call 1 · 25,758,720 valid of 25,758,720 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 14.826 | 14.859 | 0.998× [0.995674, 1.000294] |
| Astropy + NumPy slice | 0.980 | 0.984 | 1.001× [0.991790, 1.009656] |
| Rastropy · ZScale | 1.127 | 1.136 | 0.994× [0.980287, 1.005125] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 15.121× [14.986654, 15.253953] | Faster | No |
| Astropy | Rastropy · ZScale | 13.168× [13.030439, 13.290323] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.868× [0.860664, 0.883906] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 14.830 | 14.864 | 212.016 | 211.836 |
| Astropy + NumPy slice | 0.982 | 0.986 | 143.652 | 143.852 |
| Rastropy · ZScale | 1.130 | 1.138 | 146.258 | 145.504 |

## In memory · Three darks

[Raw visits](dark3.json) · 48 rounds · Calls per visit 1 · Ranges per call 1 · 25,758,720 valid of 25,758,720 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 14.801 | 14.808 | 1.000× [0.997143, 1.001273] |
| Astropy + NumPy slice | 0.994 | 0.993 | 1.005× [0.990125, 1.010325] |
| Rastropy · ZScale | 1.144 | 1.140 | 1.003× [0.988091, 1.020893] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 14.951× [14.848389, 15.055090] | Faster | No |
| Astropy | Rastropy · ZScale | 12.972× [12.856169, 13.064515] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.865× [0.853390, 0.877242] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 14.805 | 14.810 | 212.410 | 212.496 |
| Astropy + NumPy slice | 0.996 | 0.996 | 143.680 | 142.988 |
| Rastropy · ZScale | 1.146 | 1.144 | 146.293 | 146.082 |

## In memory · Six biases · shared range

[Raw visits](bias6.json) · 48 rounds · Calls per visit 1 · Ranges per call 1 · 51,517,440 valid of 51,517,440 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 29.981 | 30.019 | 0.998× [0.997420, 1.000864] |
| Astropy + NumPy slice | 0.998 | 1.001 | 0.999× [0.991727, 1.006444] |
| Rastropy · ZScale | 1.145 | 1.144 | 1.002× [0.991385, 1.010823] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 30.131× [29.955633, 30.307339] | Faster | No |
| Astropy | Rastropy · ZScale | 26.110× [25.904374, 26.350056] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.869× [0.861717, 0.876209] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 29.976 | 30.023 | 339.488 | 339.324 |
| Astropy + NumPy slice | 1.001 | 1.004 | 192.188 | 192.129 |
| Rastropy · ZScale | 1.148 | 1.147 | 195.336 | 194.660 |

## In memory · Six biases · separate ranges

[Raw visits](each6.json) · 48 rounds · Calls per visit 1 · Ranges per call 6 · 51,517,440 valid of 51,517,440 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 27.034 | 27.345 | 0.989× [0.986349, 0.991495] |
| Astropy + NumPy slice | 4.446 | 4.399 | 1.011× [1.007221, 1.016173] |
| Rastropy · ZScale | 4.757 | 4.920 | 0.965× [0.963531, 0.967022] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 6.085× [6.062127, 6.112153] | Faster | No |
| Astropy | Rastropy · ZScale | 5.698× [5.683322, 5.717369] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.935× [0.931930, 0.938856] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 27.036 | 27.351 | 200.324 | 200.898 |
| Astropy + NumPy slice | 4.449 | 4.402 | 192.801 | 192.047 |
| Rastropy · ZScale | 4.760 | 4.923 | 194.789 | 194.621 |

## In memory · Mixed set · shared range (stress test)

[Raw visits](all24.json) · 48 rounds · Calls per visit 1 · Ranges per call 1 · 206,069,760 valid of 206,069,760 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 113.181 | 113.158 | 1.001× [0.999812, 1.001560] |
| Astropy + NumPy slice | 0.993 | 0.987 | 1.007× [0.997650, 1.012249] |
| Rastropy · ZScale | 1.141 | 1.129 | 1.007× [0.999072, 1.016985] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 113.944× [113.218128, 114.759322] | Faster | Yes |
| Astropy | Rastropy · ZScale | 99.245× [98.633263, 99.792417] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.871× [0.864150, 0.876292] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 113.179 | 113.157 | 1,076.285 | 1,076.312 |
| Astropy + NumPy slice | 0.996 | 0.989 | 487.008 | 486.762 |
| Rastropy · ZScale | 1.144 | 1.133 | 489.523 | 489.625 |

## In memory · Mixed set · separate ranges

[Raw visits](each24.json) · 48 rounds · Calls per visit 1 · Ranges per call 24 · 206,069,760 valid of 206,069,760 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 105.649 | 106.555 | 0.991× [0.986525, 0.996214] |
| Astropy + NumPy slice | 16.243 | 16.490 | 0.985× [0.981003, 0.988560] |
| Rastropy · ZScale | 17.281 | 17.247 | 1.003× [1.000189, 1.006627] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 6.497× [6.467869, 6.525496] | Faster | No |
| Astropy | Rastropy · ZScale | 6.089× [6.065950, 6.132789] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.939× [0.935962, 0.942065] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 105.560 | 106.559 | 494.953 | 494.980 |
| Astropy + NumPy slice | 16.246 | 16.493 | 486.895 | 486.836 |
| Rastropy · ZScale | 17.284 | 17.250 | 489.512 | 489.477 |

## In memory · Hubble ACS

[Raw visits](hst.json) · 48 rounds · Calls per visit 2 · Ranges per call 1 · 8,388,608 valid of 8,388,608 pixels · contrast 0.25

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 8.687 | 8.741 | 0.994× [0.989032, 0.996840] |
| Astropy + NumPy slice | 3.469 | 3.435 | 1.009× [1.006180, 1.012929] |
| Rastropy · ZScale | 2.192 | 2.195 | 0.998× [0.995307, 1.001519] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 2.502× [2.497174, 2.521870] | Faster | No |
| Astropy | Rastropy · ZScale | 3.964× [3.935827, 3.980795] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 1.581× [1.573647, 1.589756] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 8.690 | 8.745 | 266.336 | 267.086 |
| Astropy + NumPy slice | 3.469 | 3.437 | 266.949 | 266.289 |
| Rastropy · ZScale | 2.195 | 2.198 | 268.340 | 269.113 |

## In memory · Hubble ACS · quality mask

[Raw visits](hst_masked.json) · 48 rounds · Calls per visit 1 · Ranges per call 1 · 7,907,482 valid of 8,388,608 pixels · contrast 0.1

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 12.842 | 12.890 | 0.998× [0.995527, 0.998938] |
| Astropy + NumPy slice | 12.891 | 12.890 | 0.999× [0.997885, 1.000996] |
| Rastropy · ZScale | 3.404 | 3.392 | 1.003× [0.998926, 1.004922] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 0.998× [0.996106, 0.999429] | Inconclusive | No |
| Astropy | Rastropy · ZScale | 3.775× [3.765425, 3.791970] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 3.784× [3.776109, 3.800237] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 12.848 | 12.895 | 274.195 | 274.238 |
| Astropy + NumPy slice | 12.896 | 12.895 | 274.238 | 274.227 |
| Rastropy · ZScale | 3.408 | 3.396 | 276.520 | 276.402 |

## In memory · TESS · single exposure

[Raw visits](tess.json) · 48 rounds · Calls per visit 3 · Ranges per call 1 · 4,438,608 valid of 4,438,608 pixels · contrast 0.2

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 4.295 | 4.318 | 0.994× [0.990106, 0.998977] |
| Astropy + NumPy slice | 2.116 | 2.121 | 0.995× [0.987144, 1.004907] |
| Rastropy · ZScale | 1.576 | 1.566 | 1.004× [0.997581, 1.008315] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 2.027× [2.013088, 2.039620] | Faster | No |
| Astropy | Rastropy · ZScale | 2.730× [2.712884, 2.736715] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 1.346× [1.331796, 1.356015] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 4.299 | 4.321 | 124.555 | 125.191 |
| Astropy + NumPy slice | 2.118 | 2.123 | 124.773 | 124.594 |
| Rastropy · ZScale | 1.579 | 1.569 | 126.691 | 126.961 |

## In memory · TESS · ten exposures

[Raw visits](tess_cube.json) · 48 rounds · Calls per visit 1 · Ranges per call 1 · 44,386,080 valid of 44,386,080 pixels · contrast 0.4

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 44.614 | 44.751 | 0.997× [0.995010, 0.999690] |
| Astropy + NumPy slice | 15.721 | 15.703 | 1.001× [0.998383, 1.005986] |
| Rastropy · ZScale | 7.176 | 7.197 | 0.999× [0.997304, 1.002310] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 2.837× [2.828869, 2.844355] | Faster | No |
| Astropy | Rastropy · ZScale | 6.217× [6.198364, 6.232467] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 2.189× [2.184890, 2.193048] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 44.619 | 44.752 | 459.344 | 459.277 |
| Astropy + NumPy slice | 15.721 | 15.707 | 289.828 | 290.805 |
| Rastropy · ZScale | 7.181 | 7.203 | 277.734 | 278.434 |

## FITS to PNG · VV124 science exposure

[Raw visits](sheet_vv124.json) · 40 rounds · Calls per visit 1 · Ranges per call 1 · 8,586,240 valid of 8,586,240 pixels · contrast 0.25 · 95,955 PNG bytes

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 21.152 | 22.091 | 0.957× [0.954773, 0.960693] |
| Astropy + NumPy slice | 16.493 | 16.504 | 0.999× [0.998059, 1.001398] |
| Rastropy · ZScale | 17.599 | 17.537 | 1.004× [1.001482, 1.005954] |
| Rastropy · FITS | 20.558 | 21.061 | 0.976× [0.974790, 0.977818] |
| Rastropy · FITS + ZScale | 16.229 | 16.012 | 1.014× [1.011772, 1.015402] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 1.282× [1.276493, 1.286719] | Faster | No |
| Astropy | Rastropy · ZScale | 1.201× [1.198173, 1.204291] | Faster | No |
| Astropy | Rastropy · FITS | 1.029× [1.025546, 1.031816] | Inconclusive | No |
| Astropy | Rastropy · FITS + ZScale | 1.301× [1.300155, 1.305921] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.938× [0.935291, 0.940189] | Slower | No |
| Astropy + NumPy slice | Rastropy · FITS | 0.802× [0.800896, 0.803232] | Slower | No |
| Astropy + NumPy slice | Rastropy · FITS + ZScale | 1.018× [1.015661, 1.020431] | Inconclusive | No |
| Rastropy · ZScale | Rastropy · FITS | 0.856× [0.854447, 0.858339] | Slower | No |
| Rastropy · ZScale | Rastropy · FITS + ZScale | 1.086× [1.083309, 1.087308] | Faster | No |
| Rastropy · FITS | Rastropy · FITS + ZScale | 1.268× [1.265901, 1.269066] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 21.156 | 22.095 | 118.320 | 119.047 |
| Astropy + NumPy slice | 16.497 | 16.509 | 110.000 | 110.332 |
| Rastropy · ZScale | 17.603 | 17.541 | 112.547 | 113.418 |
| Rastropy · FITS | 20.563 | 21.066 | 137.652 | 137.914 |
| Rastropy · FITS + ZScale | 16.234 | 16.016 | 121.570 | 121.434 |

## FITS to PNG · Six biases · shared range

[Raw visits](sheet_bias6.json) · 40 rounds · Calls per visit 1 · Ranges per call 1 · 51,517,440 valid of 51,517,440 pixels · contrast 0.25 · 539,660 PNG bytes

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 140.701 | 135.562 | 1.038× [1.036530, 1.039355] |
| Astropy + NumPy slice | 106.332 | 111.340 | 0.955× [0.954365, 0.956899] |
| Rastropy · ZScale | 111.497 | 106.303 | 1.047× [1.046452, 1.048929] |
| Rastropy · FITS | 113.525 | 113.561 | 1.001× [0.990442, 1.001945] |
| Rastropy · FITS + ZScale | 83.607 | 85.163 | 0.983× [0.979879, 0.992497] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 1.322× [1.320467, 1.324731] | Faster | No |
| Astropy | Rastropy · ZScale | 1.263× [1.260629, 1.264949] | Faster | No |
| Astropy | Rastropy · FITS | 1.240× [1.238992, 1.241132] | Faster | No |
| Astropy | Rastropy · FITS + ZScale | 1.684× [1.680206, 1.684460] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.954× [0.953631, 0.955966] | Inconclusive | No |
| Astropy + NumPy slice | Rastropy · FITS | 0.937× [0.935852, 0.938459] | Slower | No |
| Astropy + NumPy slice | Rastropy · FITS + ZScale | 1.273× [1.269261, 1.275052] | Faster | No |
| Rastropy · ZScale | Rastropy · FITS | 0.982× [0.980189, 0.983704] | Inconclusive | No |
| Rastropy · ZScale | Rastropy · FITS + ZScale | 1.333× [1.330387, 1.335076] | Faster | No |
| Rastropy · FITS | Rastropy · FITS + ZScale | 1.358× [1.354123, 1.359590] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 140.701 | 135.562 | 323.809 | 323.285 |
| Astropy + NumPy slice | 106.323 | 111.341 | 208.457 | 208.492 |
| Rastropy · ZScale | 111.489 | 106.307 | 210.945 | 211.152 |
| Rastropy · FITS | 113.521 | 113.566 | 350.516 | 350.594 |
| Rastropy · FITS + ZScale | 83.610 | 85.157 | 203.598 | 203.539 |

## FITS to PNG · Six biases · separate ranges

[Raw visits](sheet_each6.json) · 40 rounds · Calls per visit 1 · Ranges per call 6 · 51,517,440 valid of 51,517,440 pixels · contrast 0.25 · 597,770 PNG bytes

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 132.952 | 132.722 | 1.001× [0.998640, 1.002983] |
| Astropy + NumPy slice | 111.217 | 105.553 | 1.053× [1.051966, 1.055444] |
| Rastropy · ZScale | 111.352 | 111.573 | 0.998× [0.995996, 0.999671] |
| Rastropy · FITS | 106.311 | 108.009 | 0.984× [0.982334, 0.985279] |
| Rastropy · FITS + ZScale | 83.310 | 86.090 | 0.970× [0.967179, 0.970774] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | Withheld | Unstable | — |
| Astropy | Rastropy · ZScale | 1.193× [1.191807, 1.197038] | Faster | No |
| Astropy | Rastropy · FITS | 1.249× [1.245612, 1.250642] | Faster | No |
| Astropy | Rastropy · FITS + ZScale | 1.594× [1.591583, 1.597384] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | Withheld | Unstable | — |
| Astropy + NumPy slice | Rastropy · FITS | Withheld | Unstable | — |
| Astropy + NumPy slice | Rastropy · FITS + ZScale | Withheld | Unstable | — |
| Rastropy · ZScale | Rastropy · FITS | 1.046× [1.043242, 1.048208] | Inconclusive | No |
| Rastropy · ZScale | Rastropy · FITS + ZScale | 1.336× [1.333790, 1.338608] | Faster | No |
| Rastropy · FITS | Rastropy · FITS + ZScale | 1.278× [1.275634, 1.280479] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 132.941 | 132.707 | 208.598 | 208.504 |
| Astropy + NumPy slice | 111.214 | 105.539 | 209.246 | 208.598 |
| Rastropy · ZScale | 111.357 | 111.578 | 211.863 | 211.082 |
| Rastropy · FITS | 106.310 | 108.000 | 211.512 | 211.328 |
| Rastropy · FITS + ZScale | 83.315 | 86.095 | 203.488 | 203.508 |

## FITS to PNG · Mixed set · shared range (stress test)

[Raw visits](sheet_all24.json) · 40 rounds · Calls per visit 1 · Ranges per call 1 · 206,069,760 valid of 206,069,760 pixels · contrast 0.25 · 442,529 PNG bytes

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 582.982 | 584.300 | 0.998× [0.996950, 0.998335] |
| Astropy + NumPy slice | 450.932 | 471.080 | 0.957× [0.956091, 0.958103] |
| Rastropy · ZScale | 469.172 | 468.872 | 1.001× [0.999493, 1.001546] |
| Rastropy · FITS | 474.789 | 474.675 | 1.000× [0.998849, 1.000763] |
| Rastropy · FITS + ZScale | 362.421 | 360.257 | 1.005× [1.002104, 1.008645] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 1.292× [1.291318, 1.293250] | Faster | No |
| Astropy | Rastropy · ZScale | 1.243× [1.240551, 1.243153] | Faster | No |
| Astropy | Rastropy · FITS | 1.228× [1.226787, 1.229203] | Faster | No |
| Astropy | Rastropy · FITS + ZScale | 1.609× [1.606021, 1.611656] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 0.961× [0.960450, 0.961946] | Inconclusive | No |
| Astropy + NumPy slice | Rastropy · FITS | 0.950× [0.949414, 0.950844] | Slower | No |
| Astropy + NumPy slice | Rastropy · FITS + ZScale | 1.246× [1.241650, 1.246725] | Faster | No |
| Rastropy · ZScale | Rastropy · FITS | 0.989× [0.987483, 0.989033] | Inconclusive | No |
| Rastropy · ZScale | Rastropy · FITS + ZScale | 1.296× [1.293071, 1.297303] | Faster | No |
| Rastropy · FITS | Rastropy · FITS + ZScale | 1.310× [1.307514, 1.312242] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 582.917 | 584.251 | 1,060.219 | 1,060.125 |
| Astropy + NumPy slice | 450.912 | 471.072 | 503.324 | 503.277 |
| Rastropy · ZScale | 469.148 | 468.852 | 506.535 | 505.742 |
| Rastropy · FITS | 474.766 | 474.677 | 1,087.766 | 1,087.918 |
| Rastropy · FITS + ZScale | 362.420 | 360.249 | 498.305 | 498.387 |

## FITS to PNG · Mixed set · separate ranges

[Raw visits](sheet_each24.json) · 40 rounds · Calls per visit 1 · Ranges per call 24 · 206,069,760 valid of 206,069,760 pixels · contrast 0.25 · 2,364,900 PNG bytes

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 523.106 | 524.016 | 0.998× [0.997465, 0.999286] |
| Astropy + NumPy slice | 439.597 | 439.820 | 0.999× [0.998317, 0.999998] |
| Rastropy · ZScale | 438.225 | 439.829 | 0.996× [0.995524, 0.997048] |
| Rastropy · FITS | 417.785 | 417.357 | 1.001× [0.993848, 1.003486] |
| Rastropy · FITS + ZScale | 331.740 | 334.148 | 0.996× [0.988829, 1.007067] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 1.190× [1.188891, 1.191421] | Faster | No |
| Astropy | Rastropy · ZScale | 1.194× [1.192769, 1.194815] | Faster | No |
| Astropy | Rastropy · FITS | 1.252× [1.250332, 1.253036] | Faster | No |
| Astropy | Rastropy · FITS + ZScale | 1.578× [1.575387, 1.579416] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 1.003× [1.002176, 1.003311] | Inconclusive | No |
| Astropy + NumPy slice | Rastropy · FITS | 1.052× [1.050758, 1.052750] | Faster | No |
| Astropy + NumPy slice | Rastropy · FITS + ZScale | 1.325× [1.324146, 1.326695] | Faster | No |
| Rastropy · ZScale | Rastropy · FITS | 1.049× [1.047770, 1.049886] | Inconclusive | No |
| Rastropy · ZScale | Rastropy · FITS + ZScale | 1.321× [1.319874, 1.321803] | Faster | No |
| Rastropy · FITS | Rastropy · FITS + ZScale | 1.260× [1.258497, 1.261115] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 523.079 | 524.008 | 503.160 | 503.312 |
| Astropy + NumPy slice | 439.588 | 439.805 | 503.141 | 503.227 |
| Rastropy · ZScale | 438.206 | 439.784 | 505.941 | 505.762 |
| Rastropy · FITS | 417.754 | 417.321 | 506.230 | 506.391 |
| Rastropy · FITS + ZScale | 331.735 | 334.123 | 498.262 | 498.289 |

## FITS to PNG · TESS · ten exposures

[Raw visits](sheet_tess.json) · 40 rounds · Calls per visit 1 · Ranges per call 1 · 44,386,080 valid of 44,386,080 pixels · contrast 0.4 · 604,831 PNG bytes

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 112.827 | 112.509 | 1.003× [1.001452, 1.004166] |
| Astropy + NumPy slice | 84.076 | 84.159 | 0.999× [0.997056, 1.000718] |
| Rastropy · ZScale | 74.135 | 74.271 | 0.997× [0.995287, 1.000664] |
| Rastropy · FITS | 112.948 | 113.305 | 0.996× [0.994876, 0.998069] |
| Rastropy · FITS + ZScale | 74.413 | 74.859 | 0.994× [0.991450, 0.995516] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Astropy + NumPy slice | 1.343× [1.340843, 1.345390] | Faster | No |
| Astropy | Rastropy · ZScale | 1.522× [1.520331, 1.523956] | Faster | No |
| Astropy | Rastropy · FITS | 0.999× [0.998105, 1.000937] | Inconclusive | No |
| Astropy | Rastropy · FITS + ZScale | 1.516× [1.514755, 1.518034] | Faster | No |
| Astropy + NumPy slice | Rastropy · ZScale | 1.133× [1.131729, 1.135347] | Faster | No |
| Astropy + NumPy slice | Rastropy · FITS | 0.745× [0.742733, 0.745813] | Slower | No |
| Astropy + NumPy slice | Rastropy · FITS + ZScale | 1.129× [1.128144, 1.130694] | Faster | No |
| Rastropy · ZScale | Rastropy · FITS | 0.657× [0.654959, 0.657800] | Slower | No |
| Rastropy · ZScale | Rastropy · FITS + ZScale | 0.997× [0.995383, 0.997600] | Inconclusive | No |
| Rastropy · FITS | Rastropy · FITS + ZScale | 1.517× [1.515441, 1.519655] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 112.832 | 112.511 | 475.070 | 475.293 |
| Astropy + NumPy slice | 84.081 | 84.164 | 306.531 | 306.766 |
| Rastropy · ZScale | 74.136 | 74.277 | 266.309 | 267.156 |
| Rastropy · FITS | 112.953 | 113.292 | 486.324 | 486.672 |
| Rastropy · FITS + ZScale | 74.412 | 74.858 | 275.410 | 275.137 |

[Record identities](pins.json) · [Pixel evidence](reference.json) ·
[Assumptions and parity gaps](PROOF.md) · [Preview script](../../../examples/zscale_sheet.py)

These warm, single-host results describe the listed images. They do not
estimate the fraction of astronomers' work that would benefit.
