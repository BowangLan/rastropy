# SunPy and coordinate measurements

## Corrected package

[Design and timing boundaries](REPORT.md#measurement-design) · [Data](AUDIT.json) · [Plot](timings.html)

128 Ki, 1 Mi and 4 Mi mean 131,072, 1,048,576 and 4,194,304 elements.
Times are medians in milliseconds. A1 and A2 execute the same reference code.
R uses the packaged candidate. V times direct NumPy arithmetic on component cases.
A ratio above one favors R. Brackets give paired 95% bootstrap intervals.
The verdict uses unrounded measurements. A/A marks reference drift over 5%.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SunPy · both maps | 12 | 21119.467 | 20385.781 | 18266.007 | — | 1.156 [1.008, 1.255] | faster |
| Split XYZ · 128 Ki | 31 | 2.870 | 2.861 | 2.387 | 3.103 | 1.203 [1.086, 1.324] | faster |
| Split XYZ · 1 Mi | 21 | 23.765 | 24.282 | 12.430 | 42.817 | 1.912 [1.773, 2.368] | faster |
| Split XYZ · 4 Mi | 15 | 461.585 | 438.561 | 218.333 | 902.045 | 2.114 [1.765, 2.324] | inconclusive (A/A) |
| Interleaved XYZ · 128 Ki | 31 | 4.038 | 3.982 | 2.411 | 3.990 | 1.675 [1.606, 1.799] | faster |
| Interleaved XYZ · 1 Mi | 21 | 138.500 | 148.895 | 84.566 | 148.728 | 1.638 [1.296, 2.218] | inconclusive (A/A) |
| Interleaved XYZ · 4 Mi | 15 | 552.115 | 516.467 | 257.215 | 963.471 | 2.147 [1.542, 2.987] | inconclusive (A/A) |
| Longitude · 128 Ki | 31 | 2.440 | 2.429 | 1.251 | 0.346 | 1.950 [1.807, 2.032] | faster |
| Longitude · 1 Mi | 21 | 27.704 | 28.901 | 9.491 | 5.372 | 2.919 [2.230, 3.640] | faster |
| Longitude · 4 Mi | 15 | 256.737 | 275.568 | 57.595 | 45.560 | 4.458 [2.963, 5.567] | inconclusive (A/A) |

### Stability and NumPy comparison

A/A compares the reference runs. V omits class and unit handling.
The NumPy ratio is unavailable for the whole example.

| Workload | A1 / A2 | V / R |
| --- | ---: | ---: |
| SunPy · both maps | 1.036 [0.918, 1.080] | — |
| Split XYZ · 128 Ki | 1.003 [0.962, 1.065] | 1.300 [1.175, 1.441] |
| Split XYZ · 1 Mi | 0.979 [0.431, 1.289] | 3.445 [3.109, 3.766] |
| Split XYZ · 4 Mi | 1.052 [0.855, 1.256] | 4.132 [3.471, 4.821] |
| Interleaved XYZ · 128 Ki | 1.014 [0.885, 1.092] | 1.655 [1.532, 1.761] |
| Interleaved XYZ · 1 Mi | 0.930 [0.647, 1.086] | 1.759 [1.337, 2.496] |
| Interleaved XYZ · 4 Mi | 1.069 [0.952, 1.329] | 3.746 [2.701, 4.905] |
| Longitude · 128 Ki | 1.005 [0.972, 1.048] | 0.276 [0.256, 0.291] |
| Longitude · 1 Mi | 0.959 [0.676, 1.223] | 0.566 [0.433, 0.676] |
| Longitude · 4 Mi | 0.932 [0.713, 1.268] | 0.791 [0.585, 1.109] |

## Label error

First corrected component run. The logged CPU was stale. Excluded from the main comparison.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Split XYZ · 128 Ki | 31 | 2.863 | 2.853 | 2.124 | 3.286 | 1.348 [1.268, 1.451] | faster |
| Split XYZ · 1 Mi | 21 | 24.310 | 24.452 | 12.966 | 43.039 | 1.875 [1.656, 2.092] | faster |
| Split XYZ · 4 Mi | 15 | 514.239 | 542.963 | 331.299 | 1082.342 | 1.552 [1.377, 2.053] | inconclusive (A/A) |
| Interleaved XYZ · 128 Ki | 31 | 4.585 | 4.401 | 2.634 | 4.121 | 1.740 [1.534, 1.923] | faster |
| Interleaved XYZ · 1 Mi | 21 | 112.103 | 119.762 | 58.591 | 139.308 | 1.913 [1.490, 2.762] | inconclusive (A/A) |
| Interleaved XYZ · 4 Mi | 15 | 611.350 | 530.635 | 262.195 | 1054.490 | 2.332 [1.427, 2.584] | inconclusive (A/A) |
| Longitude · 128 Ki | 31 | 2.619 | 2.648 | 1.309 | 0.413 | 2.001 [1.831, 2.092] | faster |
| Longitude · 1 Mi | 21 | 24.907 | 24.116 | 8.502 | 4.819 | 2.929 [2.666, 3.164] | faster |
| Longitude · 4 Mi | 15 | 289.200 | 355.446 | 68.149 | 56.929 | 4.244 [2.745, 4.820] | inconclusive (A/A) |

### Stability and NumPy comparison

A/A compares the reference runs. V omits class and unit handling.
The NumPy ratio is unavailable for the whole example.

| Workload | A1 / A2 | V / R |
| --- | ---: | ---: |
| Split XYZ · 128 Ki | 1.004 [0.941, 1.089] | 1.547 [1.413, 1.636] |
| Split XYZ · 1 Mi | 0.994 [0.443, 1.228] | 3.319 [2.994, 4.483] |
| Split XYZ · 4 Mi | 0.947 [0.803, 1.278] | 3.267 [2.534, 4.136] |
| Interleaved XYZ · 128 Ki | 1.042 [0.977, 1.153] | 1.564 [1.401, 1.898] |
| Interleaved XYZ · 1 Mi | 0.936 [0.731, 1.212] | 2.378 [1.702, 3.653] |
| Interleaved XYZ · 4 Mi | 1.152 [0.869, 1.293] | 4.022 [2.402, 5.069] |
| Longitude · 128 Ki | 0.989 [0.938, 1.047] | 0.315 [0.278, 0.343] |
| Longitude · 1 Mi | 1.033 [0.950, 1.134] | 0.567 [0.465, 0.645] |
| Longitude · 4 Mi | 0.814 [0.467, 1.186] | 0.835 [0.484, 1.312] |

## Initial

Results before the scalar-limit correction.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SunPy · both maps | 12 | 19665.345 | 19432.351 | 16312.086 | — | 1.206 [1.036, 1.316] | faster |
| Split XYZ · 128 Ki | 31 | 2.488 | 2.494 | 1.934 | 2.538 | 1.286 [1.239, 1.377] | faster |
| Split XYZ · 1 Mi | 21 | 22.979 | 28.009 | 14.014 | 51.929 | 1.640 [1.392, 3.975] | inconclusive (A/A) |
| Split XYZ · 4 Mi | 15 | 531.647 | 442.845 | 237.678 | 825.967 | 2.237 [1.819, 2.994] | inconclusive (A/A) |
| Interleaved XYZ · 128 Ki | 31 | 3.828 | 3.874 | 2.337 | 3.400 | 1.638 [1.525, 1.808] | faster |
| Interleaved XYZ · 1 Mi | 21 | 115.227 | 111.911 | 58.341 | 121.397 | 1.975 [1.670, 2.332] | faster |
| Interleaved XYZ · 4 Mi | 15 | 485.840 | 506.893 | 246.596 | 960.490 | 1.970 [1.497, 2.313] | faster |
| Longitude · 128 Ki | 31 | 2.324 | 2.330 | 1.231 | 0.334 | 1.889 [1.798, 2.011] | faster |
| Longitude · 1 Mi | 21 | 26.623 | 26.532 | 8.907 | 5.220 | 2.989 [2.301, 3.308] | faster |
| Longitude · 4 Mi | 15 | 254.289 | 260.488 | 86.987 | 78.407 | 2.923 [2.572, 4.000] | faster |

### Stability and NumPy comparison

A/A compares the reference runs. V omits class and unit handling.
The NumPy ratio is unavailable for the whole example.

| Workload | A1 / A2 | V / R |
| --- | ---: | ---: |
| SunPy · both maps | 1.012 [0.893, 1.109] | — |
| Split XYZ · 128 Ki | 0.998 [0.962, 1.068] | 1.312 [1.237, 1.439] |
| Split XYZ · 1 Mi | 0.820 [0.383, 2.146] | 3.706 [2.801, 4.182] |
| Split XYZ · 4 Mi | 1.201 [0.830, 1.404] | 3.475 [2.939, 4.458] |
| Interleaved XYZ · 128 Ki | 0.988 [0.900, 1.101] | 1.455 [1.314, 1.632] |
| Interleaved XYZ · 1 Mi | 1.030 [0.869, 1.135] | 2.081 [1.775, 2.534] |
| Interleaved XYZ · 4 Mi | 0.958 [0.716, 1.116] | 3.895 [3.176, 4.475] |
| Longitude · 128 Ki | 0.997 [0.954, 1.032] | 0.272 [0.247, 0.301] |
| Longitude · 1 Mi | 1.003 [0.826, 1.089] | 0.586 [0.432, 0.724] |
| Longitude · 4 Mi | 0.976 [0.836, 1.205] | 0.901 [0.623, 1.253] |
