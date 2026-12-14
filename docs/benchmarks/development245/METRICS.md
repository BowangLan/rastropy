# ZTF catalog timings

[Report](REPORT.md) · [Interactive results](timings.html) · [Schedule](design.md) · [Audit](AUDIT.json)

Medians of eight calls in milliseconds. A and B are repeated Astropy calls, C uses NumPy lexsort and D uses Rastropy. Brackets give paired 95% bootstrap intervals. A larger A/D ratio favors Rastropy. The two clocks overlap.

## Order only

| Task | Rows | A ms | B ms | C ms | D ms | A/D speedup | 100× |
|---|---:|---:|---:|---:|---:|---:|---|
| [Visits · medium](raw/medium-measure.jsonl) | 144,957 | 196.270 | 179.668 | 22.387 | 1.329 | 147.735 [135.883, 176.025] | Below threshold |
| [Visits · large](raw/large-measure.jsonl) | 2,483,883 | 4,019.945 | 4,279.427 | 956.285 | 50.594 | 79.455 [70.767, 87.502] | Below threshold |
| [Visits · super](raw/super-measure.jsonl) | 18,700,759 | 34,979.722 | 34,287.997 | 11,718.455 | 548.248 | 63.803 [48.549, 71.733] | Below threshold |
| [Detector groups](raw/detector-measure.jsonl) | 899,259 | 3,652.407 | 3,628.354 | 89.327 | 157.657 | 23.167 [19.439, 27.234] | Below threshold |
| [Sky catalog](raw/sky-measure.jsonl) | 899,259 | 4,152.794 | 4,136.316 | 232.404 | 391.923 | 10.596 [9.140, 12.455] | Below threshold |

| Task | A/B control | A/C | C/D | Directional A/D |
|---|---:|---:|---:|---|
| Visits · medium | 1.092 [0.984, 1.277] | 8.767 [7.544, 9.844] | 16.851 [15.597, 21.280] | Inconclusive |
| Visits · large | 0.939 [0.872, 0.991] | 4.204 [4.035, 4.377] | 18.901 [16.219, 21.177] | Inconclusive |
| Visits · super | 1.020 [0.943, 1.029] | 2.985 [2.726, 3.112] | 21.374 [17.317, 24.402] | Pass |
| Detector groups | 1.007 [0.973, 1.094] | 40.888 [35.811, 45.362] | 0.567 [0.472, 0.643] | Pass |
| Sky catalog | 1.004 [0.953, 1.075] | 17.869 [16.905, 19.170] | 0.593 [0.519, 0.649] | Pass |

## Order and gather all columns

| Task | Rows | A ms | B ms | C ms | D ms | A/D speedup | 100× |
|---|---:|---:|---:|---:|---:|---:|---|
| [Visits · medium](raw/medium-measure.jsonl) | 144,957 | 206.680 | 182.512 | 26.216 | 3.883 | 53.227 [45.153, 60.521] | Below threshold |
| [Visits · large](raw/large-measure.jsonl) | 2,483,883 | 4,233.379 | 4,437.266 | 1,113.444 | 222.073 | 19.063 [17.796, 20.983] | Below threshold |
| [Visits · super](raw/super-measure.jsonl) | 18,700,759 | 37,231.618 | 36,957.793 | 13,550.259 | 2,088.311 | 17.829 [16.076, 19.647] | Below threshold |
| [Detector groups](raw/detector-measure.jsonl) | 899,259 | 3,698.713 | 3,681.537 | 115.989 | 196.852 | 18.789 [15.553, 21.040] | Below threshold |
| [Sky catalog](raw/sky-measure.jsonl) | 899,259 | 4,217.722 | 4,220.132 | 302.043 | 430.177 | 9.805 [8.311, 11.369] | Below threshold |

| Task | A/B control | A/C | C/D | Directional A/D |
|---|---:|---:|---:|---|
| Visits · medium | 1.132 [0.985, 1.271] | 7.884 [4.693, 9.026] | 6.752 [6.140, 12.223] | Inconclusive |
| Visits · large | 0.954 [0.873, 0.991] | 3.802 [3.664, 3.949] | 5.014 [4.644, 5.620] | Pass |
| Visits · super | 1.007 [0.941, 1.023] | 2.748 [2.566, 2.958] | 6.489 [5.854, 7.044] | Pass |
| Detector groups | 1.005 [0.973, 1.089] | 31.888 [28.809, 35.738] | 0.589 [0.473, 0.649] | Pass |
| Sky catalog | 0.999 [0.952, 1.067] | 13.964 [13.532, 15.324] | 0.702 [0.597, 0.775] | Pass |

## CPU and memory

CPU seconds cover ordering through gathering. Peak MiB is cumulative worker RSS, including setup, checks and all four roles.

| Task | A CPU s | B CPU s | C CPU s | D CPU s | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Visits · medium | 0.20666 | 0.18167 | 0.02618 | 0.00390 | 156.5 |
| Visits · large | 4.23133 | 4.43664 | 1.11324 | 0.22187 | 368.3 |
| Visits · super | 37.21656 | 36.94534 | 13.50094 | 2.08767 | 1,434.6 |
| Detector groups | 3.69773 | 3.68057 | 0.11597 | 0.19683 | 182.3 |
| Sky catalog | 4.21669 | 4.21885 | 0.30203 | 0.43007 | 201.6 |

All measurements are from the prepared inputs. The [design](design.md) defines both thresholds and the treatment of the control pair. Speedup estimates describe this run only.
