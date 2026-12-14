# SunPy and coordinate measurements

[Design and timing boundaries](REPORT.md#measurement-design) · [Data](AUDIT.json) · [Plot](timings.html)

128 Ki, 1 Mi and 4 Mi mean 131,072, 1,048,576 and 4,194,304 elements.
Times are medians in milliseconds. A1 and A2 execute the same reference code.
R uses the packaged candidate. V times direct ERFA arithmetic on component cases.
A ratio above one favors R. Brackets give paired 95% bootstrap intervals.
The verdict uses unrounded measurements. A/A marks reference drift over 5%.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SunPy · both maps | 12 | 19494.112 | 20156.737 | 16026.317 | — | 1.216 [1.086, 1.327] | faster |
| Axis permutation · 128 Ki | 16 | 3.105 | 2.869 | 2.650 | 2.843 | 1.172 [0.917, 1.779] | inconclusive (A/A) |
| Axis permutation · 1 Mi | 12 | 31.049 | 30.099 | 17.888 | 28.040 | 1.736 [1.359, 2.943] | faster |
| Axis permutation · 4 Mi | 8 | 553.013 | 549.071 | 288.032 | 600.997 | 1.920 [1.103, 3.018] | faster |
| Rotation with Distance · 128 Ki | 16 | 2.729 | 2.927 | 2.304 | 2.280 | 1.185 [1.087, 1.238] | inconclusive (A/A) |
| Rotation with Distance · 1 Mi | 12 | 114.728 | 120.840 | 53.377 | 124.395 | 2.149 [1.410, 2.893] | inconclusive (A/A) |
| Rotation with Distance · 4 Mi | 8 | 420.562 | 374.557 | 266.728 | 406.271 | 1.577 [1.460, 2.099] | inconclusive (A/A) |
| Spherical to XYZ · 128 Ki | 16 | 7.487 | 7.548 | 7.719 | 7.107 | 0.970 [0.923, 1.009] | inconclusive |
| Spherical to XYZ · 1 Mi | 12 | 57.261 | 59.437 | 60.110 | 59.001 | 0.953 [0.767, 1.067] | inconclusive |
| Spherical to XYZ · 4 Mi | 8 | 656.897 | 594.289 | 466.775 | 675.670 | 1.407 [0.880, 1.625] | inconclusive (A/A) |
| XYZ to spherical · 128 Ki | 16 | 9.142 | 9.024 | 6.408 | 5.350 | 1.427 [1.280, 1.576] | faster |
| XYZ to spherical · 1 Mi | 12 | 89.759 | 92.457 | 70.308 | 67.569 | 1.277 [1.145, 1.385] | faster |
| XYZ to spherical · 4 Mi | 8 | 696.125 | 797.497 | 535.031 | 489.011 | 1.301 [1.013, 1.483] | inconclusive (A/A) |
| Direction to XYZ · 128 Ki | 16 | 6.307 | 6.455 | 7.664 | 6.309 | 0.823 [0.749, 0.898] | slower |
| Direction to XYZ · 1 Mi | 12 | 49.482 | 48.501 | 56.627 | 48.117 | 0.874 [0.802, 1.137] | inconclusive |
| Direction to XYZ · 4 Mi | 8 | 557.294 | 577.232 | 409.637 | 523.786 | 1.360 [0.984, 1.623] | inconclusive |
| XYZ to direction · 128 Ki | 16 | 7.483 | 7.660 | 6.232 | 3.370 | 1.201 [0.939, 1.388] | inconclusive |
| XYZ to direction · 1 Mi | 12 | 90.197 | 91.875 | 69.205 | 68.584 | 1.303 [1.100, 1.561] | faster |
| XYZ to direction · 4 Mi | 8 | 686.842 | 628.350 | 474.020 | 353.889 | 1.449 [1.180, 1.586] | inconclusive (A/A) |

## Stability and ERFA comparison

A/A compares the reference runs. V uses raw arrays, with scaling, wrapping or stacking as required.
The ERFA ratio is unavailable for the whole example.

| Workload | A1 / A2 | V / R |
| --- | ---: | ---: |
| SunPy · both maps | 0.967 [0.879, 1.059] | — |
| Axis permutation · 128 Ki | 1.082 [0.878, 1.875] | 1.073 [0.866, 1.407] |
| Axis permutation · 1 Mi | 1.032 [0.725, 1.823] | 1.568 [1.441, 2.420] |
| Axis permutation · 4 Mi | 1.007 [0.817, 1.390] | 2.087 [1.570, 3.015] |
| Rotation with Distance · 128 Ki | 0.932 [0.815, 1.020] | 0.990 [0.923, 1.042] |
| Rotation with Distance · 1 Mi | 0.949 [0.555, 1.231] | 2.330 [1.520, 3.380] |
| Rotation with Distance · 4 Mi | 1.123 [0.917, 1.641] | 1.523 [1.400, 1.865] |
| Spherical to XYZ · 128 Ki | 0.992 [0.926, 1.034] | 0.921 [0.889, 0.957] |
| Spherical to XYZ · 1 Mi | 0.963 [0.843, 1.177] | 0.982 [0.814, 1.547] |
| Spherical to XYZ · 4 Mi | 1.105 [0.866, 1.374] | 1.448 [0.762, 1.844] |
| XYZ to spherical · 128 Ki | 1.013 [0.970, 1.119] | 0.835 [0.727, 0.901] |
| XYZ to spherical · 1 Mi | 0.971 [0.924, 1.073] | 0.961 [0.830, 1.040] |
| XYZ to spherical · 4 Mi | 0.873 [0.769, 1.087] | 0.914 [0.631, 0.993] |
| Direction to XYZ · 128 Ki | 0.977 [0.917, 1.048] | 0.823 [0.747, 0.870] |
| Direction to XYZ · 1 Mi | 1.020 [0.959, 1.260] | 0.850 [0.807, 0.932] |
| Direction to XYZ · 4 Mi | 0.965 [0.794, 1.256] | 1.279 [0.918, 1.612] |
| XYZ to direction · 128 Ki | 0.977 [0.822, 1.139] | 0.541 [0.425, 0.600] |
| XYZ to direction · 1 Mi | 0.982 [0.678, 1.311] | 0.991 [0.811, 1.239] |
| XYZ to direction · 4 Mi | 1.093 [0.894, 1.189] | 0.747 [0.617, 0.854] |
