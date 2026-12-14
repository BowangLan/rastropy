# Image block measurements

[Design and timing boundaries](REPORT.md#measurement-design) · [Data](AUDIT.json) · [Plot](timings.html)

Times are medians in milliseconds. A1 and A2 execute the same reference code.
R uses the packaged candidate. V is the alternative algorithm where available.
A ratio above one favors R. Brackets give paired 95% bootstrap intervals.
The verdict uses unrounded measurements. A/A marks reference drift over 5%.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Horsehead · flux | 31 | 8.365 | 7.909 | 1.411 | 1.962 | 5.930 [5.321, 6.360] | inconclusive (A/A) |
| Horsehead · restore | 31 | 6.365 | 6.519 | 1.973 | 6.056 | 3.226 [2.912, 3.533] | faster |
| CCDProc · 2×2 sum | 24 | 96.389 | 84.009 | 8.008 | — | 12.036 [10.796, 15.348] | inconclusive (A/A) |
| CCDProc · 4×4 mean | 18 | 51.775 | 53.341 | 14.003 | — | 3.697 [3.471, 3.956] | faster |
| CCDProc · restore | 18 | 222.804 | 233.079 | 202.206 | — | 1.102 [0.937, 1.544] | inconclusive |
| CCDProc · FITS + sum | 18 | 101.979 | 105.749 | 28.209 | — | 3.615 [3.187, 4.086] | faster |
| CCDProc · 14 frames | 12 | 1775.494 | 1716.330 | 490.225 | — | 3.622 [2.521, 4.343] | faster |
| Photutils · count map | 30 | 2.984 | 3.152 | 3.396 | — | 0.878 [0.824, 0.928] | inconclusive (A/A) |
| Photutils · fit + map | 18 | 105.822 | 100.891 | 98.226 | — | 1.077 [1.025, 1.204] | inconclusive |
| Flux · 512² | 31 | 2.893 | 2.851 | 0.640 | 0.563 | 4.519 [4.007, 5.040] | faster |
| Flux · 2048² | 21 | 41.413 | 40.320 | 3.059 | 7.213 | 13.539 [12.011, 14.365] | faster |
| Flux · 4096² | 15 | 225.151 | 227.181 | 64.494 | 90.009 | 3.491 [3.121, 4.448] | faster |
| Restore · 512² | 31 | 2.439 | 2.494 | 1.045 | 2.140 | 2.334 [2.192, 2.431] | faster |
| Restore · 2048² | 21 | 69.311 | 70.908 | 18.086 | 52.763 | 3.832 [3.242, 9.790] | faster |
| Restore · 4096² | 15 | 314.488 | 332.477 | 111.129 | 231.817 | 2.830 [2.316, 3.675] | inconclusive (A/A) |
| Bad pixels · 512² | 31 | 4.226 | 4.130 | 1.751 | 4.019 | 2.414 [2.074, 2.737] | faster |
| Bad pixels · 2048² | 21 | 60.198 | 64.358 | 23.249 | 62.417 | 2.589 [2.345, 3.149] | inconclusive (A/A) |
| Bad pixels · 4096² | 15 | 425.684 | 430.798 | 275.123 | 491.633 | 1.547 [1.256, 1.825] | faster |
| Mask · 512² | 31 | 2.078 | 2.084 | 1.078 | 1.920 | 1.928 [1.889, 2.126] | faster |
| Mask · 2048² | 21 | 30.156 | 28.837 | 11.224 | 28.899 | 2.687 [2.328, 2.921] | faster |
| Mask · 4096² | 15 | 120.845 | 131.777 | 42.546 | 118.753 | 2.840 [2.308, 3.618] | inconclusive (A/A) |

## Stability, alternative algorithm and peak resident memory

Memory covers interpreter, setup and execution in separate processes.
Photutils and CCDProc have no per-role peak RSS. Dashes mark missing data.

| Workload | A1 / A2 | V / R | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| Horsehead · flux | 1.058 [0.963, 1.115] | 1.391 [1.257, 1.535] | 141.2 | 143.1 |
| Horsehead · restore | 0.976 [0.895, 1.059] | 3.069 [2.747, 3.333] | 148.9 | 146.3 |
| CCDProc · 2×2 sum | 1.147 [1.032, 1.415] | — | — | — |
| CCDProc · 4×4 mean | 0.971 [0.949, 1.034] | — | — | — |
| CCDProc · restore | 0.956 [0.794, 1.271] | — | — | — |
| CCDProc · FITS + sum | 0.964 [0.890, 1.041] | — | — | — |
| CCDProc · 14 frames | 1.034 [0.877, 1.143] | — | — | — |
| Photutils · count map | 0.947 [0.888, 1.013] | — | — | — |
| Photutils · fit + map | 1.049 [0.951, 1.158] | — | — | — |
| Flux · 512² | 1.015 [0.946, 1.110] | 0.880 [0.791, 0.954] | 138.8 | 139.6 |
| Flux · 2048² | 1.027 [0.876, 1.134] | 2.358 [2.238, 2.674] | 154.7 | 154.9 |
| Flux · 4096² | 0.991 [0.827, 1.142] | 1.396 [1.130, 1.790] | 202.9 | 203.0 |
| Restore · 512² | 0.978 [0.872, 1.062] | 2.048 [1.950, 2.174] | 141.9 | 141.2 |
| Restore · 2048² | 0.977 [0.896, 1.301] | 2.917 [2.367, 6.252] | 191.4 | 172.7 |
| Restore · 4096² | 0.946 [0.781, 1.140] | 2.086 [1.759, 2.527] | 334.7 | 275.7 |
| Bad pixels · 512² | 1.023 [0.931, 1.167] | 2.295 [1.997, 2.456] | 141.2 | 141.1 |
| Bad pixels · 2048² | 0.935 [0.860, 1.137] | 2.685 [2.407, 3.184] | 180.4 | 181.6 |
| Bad pixels · 4096² | 0.988 [0.828, 1.137] | 1.787 [1.485, 2.258] | 306.6 | 310.6 |
| Mask · 512² | 0.997 [0.974, 1.087] | 1.781 [1.679, 1.855] | 138.8 | 139.1 |
| Mask · 2048² | 1.046 [0.938, 1.105] | 2.575 [2.179, 2.839] | 150.8 | 150.7 |
| Mask · 4096² | 0.917 [0.765, 1.122] | 2.791 [2.245, 3.351] | 186.8 | 186.7 |
