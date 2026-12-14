# Final measurements

[Design and timing boundaries](REPORT.md#measurement-design) · [Data](AUDIT.json) · [Plot](timings.html)

Times are medians in milliseconds. A1 and A2 execute the same reference code.
R uses the packaged candidate. V is the alternative algorithm where available.
A ratio above one favors R. Brackets give paired 95% bootstrap intervals.
The verdict uses unrounded measurements. A/A marks reference drift over 5%.

| Workload | Rounds | A1 ms | A2 ms | R ms | V ms | A1 / R | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| H.E.S.S. directions | 30 | 2.939 | 2.711 | 1.593 | — | 1.845 [1.570, 2.239] | inconclusive (A/A) |
| H.E.S.S. pointing offsets | 30 | 10.621 | 10.569 | 8.930 | — | 1.189 [1.095, 1.309] | faster |
| H.E.S.S. cone | 30 | 9.213 | 9.314 | 8.821 | — | 1.044 [0.964, 1.213] | inconclusive |
| H.E.S.S. file → cone | 30 | 96.608 | 90.868 | 92.913 | — | 1.040 [0.958, 1.160] | inconclusive (A/A) |
| SDSS file → high z | 13 | 4432.934 | 4564.810 | 256.099 | 651.527 | 17.309 [15.920, 18.488] | faster |
| Contiguous f32 · 100k | 25 | 1.767 | 1.734 | 1.181 | 1.239 | 1.496 [1.398, 1.745] | faster |
| Contiguous f32 · 1M | 19 | 9.078 | 8.450 | 3.873 | 5.043 | 2.344 [1.903, 2.723] | inconclusive (A/A) |
| Contiguous f32 · 4.19M | 15 | 134.298 | 119.271 | 19.192 | 36.969 | 6.997 [6.380, 10.269] | inconclusive (A/A) |
| Interleaved f64 · 100k | 25 | 2.924 | 2.963 | 1.763 | 2.261 | 1.659 [1.580, 1.875] | faster |
| Interleaved f64 · 1M | 19 | 55.287 | 54.114 | 17.883 | 35.391 | 3.092 [2.683, 3.871] | faster |
| Interleaved f64 · 4.19M | 15 | 505.559 | 447.100 | 208.208 | 270.198 | 2.428 [1.978, 3.205] | inconclusive (A/A) |
| Interleaved f32 + cut · 100k | 25 | 23.493 | 23.699 | 22.937 | 23.626 | 1.024 [0.947, 1.284] | inconclusive |
| Interleaved f32 + cut · 1M | 19 | 234.207 | 222.203 | 246.942 | 272.855 | 0.948 [0.641, 1.187] | inconclusive (A/A) |
| Interleaved f32 + cut · 4.19M | 15 | 1864.949 | 1815.090 | 2013.282 | 1949.361 | 0.926 [0.699, 1.103] | inconclusive |

## Stability, alternative algorithm and peak resident memory

Memory covers interpreter, setup and execution in separate processes.
The Gammapy driver measures only elapsed time. Dashes mark missing data.

| Workload | A1 / A2 | V / R | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| H.E.S.S. directions | 1.084 [0.939, 1.325] | — | — | — |
| H.E.S.S. pointing offsets | 1.005 [0.930, 1.155] | — | — | — |
| H.E.S.S. cone | 0.989 [0.906, 1.122] | — | — | — |
| H.E.S.S. file → cone | 1.063 [0.962, 1.194] | — | — | — |
| SDSS file → high z | 0.971 [0.934, 1.064] | 2.544 [2.258, 3.147] | 547.7 | 203.8 |
| Contiguous f32 · 100k | 1.019 [0.986, 1.139] | 1.049 [0.964, 1.203] | 142.2 | 141.3 |
| Contiguous f32 · 1M | 1.074 [0.840, 1.199] | 1.302 [1.060, 1.646] | 173.8 | 165.7 |
| Contiguous f32 · 4.19M | 1.126 [1.002, 1.594] | 1.926 [1.732, 2.300] | 255.5 | 239.2 |
| Interleaved f64 · 100k | 0.987 [0.937, 1.124] | 1.282 [1.190, 1.511] | 146.2 | 145.2 |
| Interleaved f64 · 1M | 1.022 [0.853, 1.177] | 1.979 [1.789, 2.123] | 216.8 | 199.8 |
| Interleaved f64 · 4.19M | 1.131 [0.649, 1.319] | 1.298 [0.993, 1.719] | 463.5 | 367.2 |
| Interleaved f32 + cut · 100k | 0.991 [0.908, 1.242] | 1.030 [0.964, 1.191] | 149.1 | 148.7 |
| Interleaved f32 + cut · 1M | 1.054 [0.993, 1.269] | 1.105 [0.693, 1.248] | 242.6 | 241.9 |
| Interleaved f32 + cut · 4.19M | 1.027 [0.954, 1.213] | 0.968 [0.786, 1.141] | 559.6 | 555.1 |
