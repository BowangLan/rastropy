# Sky separation measurements

[Design and timing boundaries](REPORT.md#measurement-design) · [Data](AUDIT.json) · [Plot](timings.html)

Times are medians in milliseconds. A1 and A2 execute the same reference code.
R uses the packaged candidate. V is the alternative algorithm where available.
A ratio above one favors R. Brackets give paired 95% bootstrap intervals.
The verdict uses unrounded measurements. A/A marks reference drift over 5%.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| H.E.S.S. directions | 30 | 2.804 | 2.531 | 1.671 | — | 1.678 [1.500, 1.867] | inconclusive (A/A) |
| H.E.S.S. pointing offsets | 30 | 11.828 | 11.189 | 7.830 | — | 1.511 [1.389, 1.667] | inconclusive (A/A) |
| H.E.S.S. cone | 30 | 9.982 | 8.966 | 6.715 | — | 1.487 [1.362, 1.579] | inconclusive (A/A) |
| H.E.S.S. file → cone | 30 | 90.560 | 87.401 | 84.965 | — | 1.066 [0.962, 1.201] | inconclusive |
| SDSS file → high z | 13 | 5153.176 | 5050.240 | 285.877 | 708.286 | 18.026 [16.637, 20.077] | faster |
| ZTF · first 131k | 30 | 37.062 | 39.470 | 35.754 | — | 1.037 [0.977, 1.132] | inconclusive (A/A) |
| ZTF · 899k records | 18 | 273.374 | 278.961 | 189.346 | — | 1.444 [1.266, 1.645] | faster |
| ZTF · 18.7M flags | 12 | 1467.038 | 1477.205 | 1514.504 | — | 0.969 [0.931, 1.181] | inconclusive |
| Center offset · 100k | 19 | 14.045 | 14.463 | 13.315 | 11.435 | 1.055 [0.977, 1.179] | inconclusive |
| Center offset · 1M | 13 | 333.520 | 288.841 | 138.570 | 374.599 | 2.407 [1.963, 2.991] | inconclusive (A/A) |
| Center offset · 4.19M | 9 | 1802.647 | 2120.653 | 653.030 | 1330.679 | 2.760 [1.979, 3.736] | inconclusive (A/A) |
| Per pointing · 100k | 19 | 587.508 | 494.878 | 96.722 | 40.604 | 6.074 [5.159, 6.405] | inconclusive (A/A) |
| Per pointing · 1M | 13 | 781.130 | 915.843 | 255.689 | 169.573 | 3.055 [2.287, 3.693] | inconclusive (A/A) |
| Per pointing · 4.19M | 9 | 1553.160 | 1452.307 | 888.336 | 668.457 | 1.748 [1.236, 2.013] | inconclusive (A/A) |
| Adjacent entries · 100k | 19 | 19.687 | 18.908 | 17.018 | 15.529 | 1.157 [1.066, 1.345] | faster |
| Adjacent entries · 1M | 13 | 302.582 | 275.702 | 167.674 | 301.290 | 1.805 [1.438, 2.084] | inconclusive (A/A) |
| Adjacent entries · 4.19M | 9 | 2494.497 | 2768.771 | 951.088 | 2177.623 | 2.623 [2.408, 2.971] | inconclusive (A/A) |
| FITS columns + cut · 100k | 19 | 25.622 | 27.523 | 21.450 | 26.122 | 1.195 [1.023, 1.715] | inconclusive (A/A) |
| FITS columns + cut · 1M | 13 | 283.173 | 262.629 | 153.841 | 285.656 | 1.841 [1.460, 2.777] | inconclusive (A/A) |
| FITS columns + cut · 4.19M | 9 | 1771.804 | 1622.037 | 780.078 | 1855.448 | 2.271 [1.891, 3.680] | inconclusive (A/A) |

## Stability, alternative algorithm and peak resident memory

Memory covers interpreter, setup and execution in separate processes.
Gammapy and ZTF have no per-role peak RSS. Dashes mark missing data.

| Workload | A1 / A2 | V / R | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| H.E.S.S. directions | 1.108 [0.968, 1.198] | — | — | — |
| H.E.S.S. pointing offsets | 1.057 [0.960, 1.125] | — | — | — |
| H.E.S.S. cone | 1.113 [0.886, 1.191] | — | — | — |
| H.E.S.S. file → cone | 1.036 [0.920, 1.162] | — | — | — |
| SDSS file → high z | 1.020 [0.872, 1.099] | 2.478 [2.196, 3.246] | 549.3 | 203.6 |
| ZTF · first 131k | 0.939 [0.893, 1.012] | — | — | — |
| ZTF · 899k records | 0.980 [0.906, 1.082] | — | — | — |
| ZTF · 18.7M flags | 0.993 [0.889, 1.223] | — | — | — |
| Center offset · 100k | 0.971 [0.908, 1.083] | 0.859 [0.842, 0.958] | 145.7 | 145.6 |
| Center offset · 1M | 1.155 [0.711, 1.368] | 2.703 [1.765, 2.914] | 215.8 | 174.5 |
| Center offset · 4.19M | 0.850 [0.586, 1.176] | 2.038 [1.608, 3.277] | 443.8 | 256.2 |
| Per pointing · 100k | 1.187 [1.090, 1.258] | 0.420 [0.352, 0.446] | 145.3 | 145.8 |
| Per pointing · 1M | 0.853 [0.725, 1.006] | 0.663 [0.493, 0.869] | 195.5 | 196.2 |
| Per pointing · 4.19M | 1.069 [0.712, 1.163] | 0.752 [0.569, 0.883] | 367.8 | 367.8 |
| Adjacent entries · 100k | 1.041 [0.907, 1.220] | 0.912 [0.890, 1.019] | 150.4 | 150.1 |
| Adjacent entries · 1M | 1.097 [0.658, 1.294] | 1.797 [1.377, 2.391] | 254.3 | 224.8 |
| Adjacent entries · 4.19M | 0.901 [0.818, 1.122] | 2.290 [1.772, 2.925] | 623.6 | 495.5 |
| FITS columns + cut · 100k | 0.931 [0.842, 1.399] | 1.218 [1.055, 1.415] | 148.7 | 148.2 |
| FITS columns + cut · 1M | 1.078 [0.874, 1.596] | 1.857 [1.514, 2.096] | 242.8 | 189.6 |
| FITS columns + cut · 4.19M | 1.092 [0.745, 1.543] | 2.379 [1.944, 2.886] | 559.6 | 354.0 |
