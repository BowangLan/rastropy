# All ZTF lookup measurements

Medians are elapsed milliseconds. A and B are independent stock Astropy runs.
C uses the lookup scope. Brackets show paired bootstrap 95% intervals.
Peak memory is the largest worker RSS across six timed repetitions in MiB.
Only the file-to-table stage is the primary endpoint. See the [method](METHOD.md).

## File to table

| Case | Rows | A ms | B ms | C ms | A/C | A/B | Peak A / B / C MiB | Qualifies |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| ZTF catalog | 65,536 | 256.478 | 226.371 | 25.906 | 9.90× [7.85–12.93] | 1.13 [1.00–1.37] | 141.3 / 141.3 / 145.4 | no |
| ZTF visits | 144,957 | 335.606 | 315.971 | 72.029 | 4.66× [3.76–5.28] | 1.06 [0.97–1.20] | 167.8 / 167.8 / 172.1 | no |
| ZTF catalog | 899,259 | 3741.510 | 3895.654 | 331.692 | 11.28× [8.11–12.91] | 0.96 [0.86–1.23] | 204.6 / 204.4 / 208.8 | no |
| ZTF visits | 1,803,118 | 1539.454 | 1793.883 | 516.718 | 2.98× [1.46–3.48] | 0.86 [0.61–1.06] | 287.2 / 287.6 / 291.9 | no |
| ZTF catalog | 4,339,839 | 16675.676 | 16542.540 | 2146.401 | 7.77× [5.86–9.66] | 1.01 [0.94–1.08] | 521.6 / 513.3 / 526.0 | no |
| ZTF visits | 18,700,759 | 8938.845 | 8978.673 | 5090.888 | 1.76× [1.56–1.92] | 1.00 [0.74–1.05] | 1078.0 / 1078.0 / 1082.2 | no |

## Select rows

| Case | Rows | A ms | B ms | C ms | A/C | A/B | Peak A / B / C MiB | Qualifies |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| ZTF catalog | 65,536 | 236.687 | 206.985 | 4.914 | 48.16× [39.59–63.19] | 1.14 [0.99–1.38] | 141.3 / 141.3 / 145.4 | no |
| ZTF visits | 144,957 | 298.040 | 281.873 | 40.857 | 7.29× [6.40–8.60] | 1.06 [0.94–1.22] | 167.8 / 167.8 / 172.1 | no |
| ZTF catalog | 899,259 | 3508.639 | 3691.958 | 92.931 | 37.76× [32.21–48.30] | 0.95 [0.85–1.11] | 204.6 / 204.4 / 208.8 | no |
| ZTF visits | 1,803,118 | 1274.052 | 1261.645 | 207.922 | 6.13× [4.13–8.36] | 1.01 [0.88–1.14] | 287.2 / 287.6 / 291.9 | no |
| ZTF catalog | 4,339,839 | 15033.676 | 14800.725 | 418.666 | 35.91× [31.55–41.07] | 1.02 [0.95–1.08] | 521.6 / 513.3 / 526.0 | no |
| ZTF visits | 18,700,759 | 4778.994 | 5123.924 | 1057.271 | 4.52× [4.36–5.33] | 0.93 [0.67–1.01] | 1078.0 / 1078.0 / 1082.2 | no |

## Look up IDs

| Case | Rows | A ms | B ms | C ms | A/C | A/B | Peak A / B / C MiB | Qualifies |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| ZTF catalog | 65,536 | 232.025 | 202.980 | 1.425 | 162.84× [132.85–191.26] | 1.14 [0.99–1.38] | 141.3 / 141.3 / 145.4 | no |
| ZTF visits | 144,957 | 266.805 | 236.688 | 8.779 | 30.39× [24.86–34.71] | 1.13 [0.96–1.27] | 167.8 / 167.8 / 172.1 | no |
| ZTF catalog | 899,259 | 3454.088 | 3630.785 | 38.925 | 88.74× [63.81–131.99] | 0.95 [0.84–1.12] | 204.6 / 204.4 / 208.8 | no |
| ZTF visits | 1,803,118 | 1130.329 | 1125.459 | 73.582 | 15.36× [9.23–21.74] | 1.00 [0.89–1.24] | 287.2 / 287.6 / 291.9 | no |
| ZTF catalog | 4,339,839 | 14739.723 | 14509.666 | 196.965 | 74.83× [65.45–92.77] | 1.02 [0.95–1.08] | 521.6 / 513.3 / 526.0 | no |
| ZTF visits | 18,700,759 | 4146.112 | 4417.905 | 404.034 | 10.26× [9.40–11.25] | 0.94 [0.65–1.03] | 1078.0 / 1078.0 / 1082.2 | no |

## Separate NumPy algorithm

The vectorized search runs after the selection on the same resident index.
Each column gives milliseconds for the explicit NumPy computation in that
worker group. The final column repeats the public lookup time for comparison.
These secondary measurements do not count towards the goal.

| Task | Rows | NumPy in A | NumPy in B | NumPy in C | Scoped `loc_indices` |
|---|---:|---:|---:|---:|---:|
| ZTF catalog | 65,536 | 1.136 | 1.108 | 1.341 | 1.425 |
| ZTF visits | 144,957 | 10.980 | 10.400 | 10.157 | 8.779 |
| ZTF catalog | 899,259 | 30.291 | 31.053 | 30.368 | 38.925 |
| ZTF visits | 1,803,118 | 46.744 | 40.853 | 39.662 | 73.582 |
| ZTF catalog | 4,339,839 | 223.298 | 235.404 | 254.590 | 196.965 |
| ZTF visits | 18,700,759 | 244.106 | 204.792 | 218.688 | 404.034 |
