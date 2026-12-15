# Matched ZTF catalog runs

Source `441f58024d1ed2c64caf64148c6748b6a87c786c` on logical CPU 1.
Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5, PyArrow 23.0.0.

All programs agreed with the earlier stock digests for every trial.
No worker reported a warning. Each scoped worker used Rust grouping
and three Rust aggregates. Only D used Rust Parquet decoding.

| Size | Objects read | Visits read | Retained | Masked | Groups | Selected |
|---|---:|---:|---:|---:|---:|---:|
| medium | 4,096 | 91,990 | 79,349 | 8,991 | 930 | 517 |
| large | 24,576 | 437,407 | 359,256 | 51,119 | 5,549 | 2,679 |
| super | 131,072 | 2,483,883 | 2,065,706 | 388,118 | 28,577 | 14,367 |

## File through selection

Times are elapsed seconds, using medians over the 12 scored rounds.
A and B use stock Astropy. C uses scoped Astropy with the same projected
PyArrow read. D uses the Rust reader extension and the same scoped calls.
Each interval is a paired bootstrap estimate at 95%. See the [method](METHOD.md).

| Size | A (s) | B (s) | C (s) | D (s) | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 5.50855 | 5.48560 | 0.50480 | 0.48603 | 1.0042 [0.9453, 1.0916] |
| large | 31.40616 | 32.26709 | 0.64848 | 0.42993 | 0.9733 [0.9391, 1.0143] |
| super | 159.20664 | 161.21760 | 1.26180 | 0.70718 | 0.9875 [0.9694, 1.0283] |

The primary comparison is A/C. A/D changes the loader. C/D compares the
two accelerated programs. Decisions use unrounded values and require the
whole control interval to remain within [0.95, 1.05].

| Size | A/C | Decision | A/D | Decision | C/D | Decision |
|---|---:|---|---:|---|---:|---|
| medium | 10.91 [9.25, 12.49] | inconclusive | 11.33 [10.22, 12.80] | inconclusive | 1.04 [0.85, 1.35] | inconclusive |
| large | 48.43 [44.00, 52.24] | inconclusive | 73.05 [59.49, 80.17] | inconclusive | 1.51 [1.18, 1.75] | inconclusive |
| super | 126.17 [119.38, 133.14] | 100× | 225.13 [203.09, 252.32] | 100× | 1.78 [1.61, 2.03] | gain |

## Diagnostics

Each stage and total CPU time use their own median in seconds. The sum
of the stage medians can differ from the median elapsed time. RSS is the
maximum measured worker peak in MiB including interpreter imports.
Round zero is excluded throughout.

| Size | Arm | Enter | Load | Group | Callbacks | Select and exit | CPU | RSS |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| medium | A | 0.000013 | 0.136595 | 0.041026 | 5.315620 | 0.002669 | 5.501141 | 140.488281 |
| medium | B | 0.000013 | 0.125408 | 0.037815 | 5.297843 | 0.002583 | 5.376101 | 140.417969 |
| medium | C | 0.300692 | 0.170302 | 0.004269 | 0.010810 | 0.002936 | 0.504758 | 144.867188 |
| medium | D | 0.299892 | 0.157848 | 0.002952 | 0.010170 | 0.002922 | 0.485722 | 130.550781 |
| large | A | 0.000014 | 0.232770 | 0.216996 | 30.983134 | 0.004177 | 31.208220 | 172.933594 |
| large | B | 0.000013 | 0.181975 | 0.238198 | 31.753749 | 0.004906 | 31.871406 | 172.933594 |
| large | C | 0.308341 | 0.285261 | 0.016410 | 0.029013 | 0.003499 | 0.647572 | 169.925781 |
| large | D | 0.310565 | 0.079241 | 0.008938 | 0.030177 | 0.003338 | 0.426377 | 133.226562 |
| super | A | 0.000014 | 0.737028 | 1.833101 | 156.922076 | 0.008344 | 159.073915 | 363.585938 |
| super | B | 0.000013 | 0.632390 | 1.733093 | 158.728959 | 0.008134 | 161.004351 | 363.535156 |
| super | C | 0.341297 | 0.747601 | 0.040092 | 0.132186 | 0.006308 | 1.260912 | 314.773438 |
| super | D | 0.313843 | 0.182072 | 0.038094 | 0.133621 | 0.005641 | 0.706310 | 161.019531 |
