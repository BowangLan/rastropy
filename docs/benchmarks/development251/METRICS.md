# Palomar CCD measurements

[Interactive results](timings.html) · [Audit](AUDIT.json) · [Image trials](raw/measure.jsonl) · [Read trials](raw/collection-measure.jsonl)

A and B repeat stock Astropy. A/B must stay within [0.95, 1.05] throughout its
95% interval and the lower speedup bound must reach 100 for a 100× pass.
Direction is a separate, weaker test. All ratios divide medians.
Intervals resample whole rounds jointly 20,000 times.

For reductions, C changes the interpolation import. D also wraps the pipeline
in the FITS scope. E uses the combined helper. The three sizes per band overlap.
The second table of durations isolates the two read calls within each
reduction for A through D. E reads stored pixels as part of its calculation.

## File to repaired image

All times are wall-clock medians in milliseconds.

| Dataset | A | B | C | D | E | A/B [95% interval] | Stable |
|---|---:|---:|---:|---:|---:|---:|---|
| g · 512 × 512 | 814.846 | 807.292 | 682.181 | 583.180 | 31.559 | 1.009 [0.878, 1.255] | no |
| i · 512 × 512 | 711.607 | 677.066 | 586.838 | 449.668 | 34.778 | 1.051 [0.813, 1.219] | no |
| g · 2,048 × 2,048 | 2052.871 | 2222.930 | 301.675 | 216.731 | 71.525 | 0.923 [0.806, 0.956] | no |
| i · 2,048 × 2,048 | 1982.172 | 1870.766 | 275.656 | 183.690 | 61.019 | 1.060 [0.970, 1.141] | no |
| g · 4,096 × 2,048 | 4159.626 | 4143.679 | 251.214 | 223.220 | 84.688 | 1.004 [0.848, 1.048] | no |
| i · 4,096 × 2,048 | 4187.482 | 4167.764 | 238.436 | 208.762 | 93.165 | 1.005 [0.964, 1.038] | yes |

| Dataset | Ratio | Speedup [95% interval] | Direction | 100× |
|---|---|---:|---|---|
| g · 512 × 512 | A/C | 1.194 [0.963, 1.489] | inconclusive | miss |
| i · 512 × 512 | A/C | 1.213 [0.966, 1.552] | inconclusive | miss |
| g · 2,048 × 2,048 | A/C | 6.805 [5.924, 7.781] | inconclusive | miss |
| i · 2,048 × 2,048 | A/C | 7.191 [5.498, 8.267] | inconclusive | miss |
| g · 4,096 × 2,048 | A/C | 16.558 [14.431, 17.770] | faster | miss |
| i · 4,096 × 2,048 | A/C | 17.562 [14.811, 18.622] | faster | miss |
| g · 512 × 512 | A/D | 1.397 [1.216, 1.762] | faster | miss |
| i · 512 × 512 | A/D | 1.583 [1.275, 2.536] | inconclusive | miss |
| g · 2,048 × 2,048 | A/D | 9.472 [8.152, 10.631] | inconclusive | miss |
| i · 2,048 × 2,048 | A/D | 10.791 [7.321, 11.828] | inconclusive | miss |
| g · 4,096 × 2,048 | A/D | 18.635 [15.661, 21.636] | faster | miss |
| i · 4,096 × 2,048 | A/D | 20.059 [17.637, 21.167] | faster | miss |
| g · 512 × 512 | A/E | 25.820 [22.177, 32.516] | faster | miss |
| i · 512 × 512 | A/E | 20.462 [12.110, 25.982] | inconclusive | miss |
| g · 2,048 × 2,048 | A/E | 28.702 [27.057, 32.289] | inconclusive | miss |
| i · 2,048 × 2,048 | A/E | 32.484 [26.932, 35.619] | inconclusive | miss |
| g · 4,096 × 2,048 | A/E | 49.117 [37.523, 51.438] | faster | miss |
| i · 4,096 × 2,048 | A/E | 44.947 [40.415, 49.760] | faster | miss |
| g · 512 × 512 | C/D | 1.170 [1.108, 1.399] | faster | — |
| i · 512 × 512 | C/D | 1.305 [1.164, 1.694] | inconclusive | — |
| g · 2,048 × 2,048 | C/D | 1.392 [1.104, 1.623] | inconclusive | — |
| i · 2,048 × 2,048 | C/D | 1.501 [1.138, 1.840] | inconclusive | — |
| g · 4,096 × 2,048 | C/D | 1.125 [0.955, 1.415] | inconclusive | — |
| i · 4,096 × 2,048 | C/D | 1.142 [1.014, 1.336] | faster | — |
| g · 512 × 512 | C/E | 21.616 [20.680, 24.348] | faster | — |
| i · 512 × 512 | C/E | 16.874 [9.157, 23.299] | inconclusive | — |
| g · 2,048 × 2,048 | C/E | 4.218 [3.750, 4.886] | inconclusive | — |
| i · 2,048 × 2,048 | C/E | 4.518 [3.685, 5.776] | inconclusive | — |
| g · 4,096 × 2,048 | C/E | 2.966 [2.331, 3.500] | faster | — |
| i · 4,096 × 2,048 | C/E | 2.559 [2.233, 3.001] | faster | — |
| g · 512 × 512 | D/E | 18.479 [16.264, 20.041] | faster | — |
| i · 512 × 512 | D/E | 12.930 [5.620, 16.243] | inconclusive | — |
| g · 2,048 × 2,048 | D/E | 3.030 [2.818, 3.659] | inconclusive | — |
| i · 2,048 × 2,048 | D/E | 3.010 [2.766, 4.387] | inconclusive | — |
| g · 4,096 × 2,048 | D/E | 2.636 [1.784, 3.203] | faster | — |
| i · 4,096 × 2,048 | D/E | 2.241 [1.931, 2.654] | faster | — |

Median process CPU seconds and cumulative high-water RSS. The peak includes allocations and validation in earlier trials.

| Dataset | A | B | C | D | E | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| g · 512 × 512 | 0.81471 | 0.80705 | 0.68207 | 0.58317 | 0.03157 | 222.9 |
| i · 512 × 512 | 0.71158 | 0.67703 | 0.58681 | 0.44959 | 0.03260 | 222.9 |
| g · 2,048 × 2,048 | 2.03806 | 2.22068 | 0.30101 | 0.21435 | 0.07144 | 237.8 |
| i · 2,048 × 2,048 | 1.98165 | 1.84735 | 0.25126 | 0.18345 | 0.06101 | 237.8 |
| g · 4,096 × 2,048 | 4.15809 | 4.14268 | 0.25120 | 0.22312 | 0.08455 | 398.2 |
| i · 4,096 × 2,048 | 4.18551 | 4.16378 | 0.23842 | 0.20869 | 0.09318 | 398.2 |

## Nested reads only

All times are wall-clock medians in milliseconds.

| Dataset | A | B | C | D | A/B [95% interval] | Stable |
|---|---:|---:|---:|---:|---:|---|
| g · 512 × 512 | 139.146 | 134.120 | 145.356 | 30.118 | 1.037 [0.886, 1.288] | no |
| i · 512 × 512 | 120.399 | 114.887 | 124.053 | 28.660 | 1.048 [0.707, 1.127] | no |
| g · 2,048 × 2,048 | 54.512 | 62.871 | 67.918 | 30.960 | 0.867 [0.733, 1.218] | no |
| i · 2,048 × 2,048 | 56.872 | 49.696 | 51.949 | 30.032 | 1.144 [1.015, 1.492] | no |
| g · 4,096 × 2,048 | 47.739 | 53.807 | 50.288 | 29.964 | 0.887 [0.836, 1.076] | no |
| i · 4,096 × 2,048 | 49.098 | 48.969 | 51.440 | 31.917 | 1.003 [0.825, 1.190] | no |

| Dataset | Ratio | Speedup [95% interval] | Direction | 100× |
|---|---|---:|---|---|
| g · 512 × 512 | A/D | 4.620 [4.002, 5.587] | faster | miss |
| i · 512 × 512 | A/D | 4.201 [2.077, 4.629] | faster | miss |
| g · 2,048 × 2,048 | A/D | 1.761 [1.429, 2.332] | inconclusive | miss |
| i · 2,048 × 2,048 | A/D | 1.894 [1.563, 2.374] | inconclusive | miss |
| g · 4,096 × 2,048 | A/D | 1.593 [0.926, 1.954] | inconclusive | miss |
| i · 4,096 × 2,048 | A/D | 1.538 [0.958, 1.943] | inconclusive | miss |
| g · 512 × 512 | C/D | 4.826 [3.833, 6.117] | faster | — |
| i · 512 × 512 | C/D | 4.328 [2.604, 5.239] | faster | — |
| g · 2,048 × 2,048 | C/D | 2.194 [1.645, 2.581] | inconclusive | — |
| i · 2,048 × 2,048 | C/D | 1.730 [1.559, 2.009] | inconclusive | — |
| g · 4,096 × 2,048 | C/D | 1.678 [0.994, 2.247] | inconclusive | — |
| i · 4,096 × 2,048 | C/D | 1.612 [1.131, 1.816] | faster | — |

For batch reads only, C calls the original Astropy function inside the
FITS scope. The whole scope is timed. No interpolation is involved.

## FITS image batches

All times are wall-clock medians in milliseconds.

| Dataset | A | B | C | A/B [95% interval] | Stable |
|---|---:|---:|---:|---:|---|
| 1 file · 8,586,240 pixels | 21.509 | 21.444 | 15.673 | 1.003 [0.930, 1.098] | no |
| 6 files · 51,517,440 pixels | 124.814 | 123.529 | 92.638 | 1.010 [0.924, 1.086] | no |
| 14 files · 120,207,360 pixels | 578.022 | 532.308 | 422.974 | 1.086 [0.920, 1.251] | no |

| Dataset | Ratio | Speedup [95% interval] | Direction | 100× |
|---|---|---:|---|---|
| 1 file · 8,586,240 pixels | A/C | 1.372 [1.233, 1.507] | faster | miss |
| 6 files · 51,517,440 pixels | A/C | 1.347 [1.189, 1.402] | faster | miss |
| 14 files · 120,207,360 pixels | A/C | 1.367 [1.238, 1.597] | inconclusive | miss |

Median process CPU seconds and cumulative high-water RSS. The peak includes allocations and validation in earlier trials.

| Dataset | A | B | C | Peak MiB |
|---|---:|---:|---:|---:|
| 1 file · 8,586,240 pixels | 0.02152 | 0.02144 | 0.01568 | 189.5 |
| 6 files · 51,517,440 pixels | 0.12311 | 0.12354 | 0.09265 | 205.9 |
| 14 files · 120,207,360 pixels | 0.57796 | 0.53226 | 0.42285 | 337.1 |
