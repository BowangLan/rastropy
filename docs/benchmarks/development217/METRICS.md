# Measured results

Ratios use median elapsed times. Brackets give paired percentile bootstrap intervals.
The A/A ratio divides the first Astropy median by the second. The screen uses the
point estimate within 5% of unity. An interval leaving this range signals additional
uncertainty even on a row labeled faster. See [methods](REPORT.md).

## SDSS DR7 compressed catalog

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Three of 74 | 4.6732 | 4.6208 | 0.6878 | 6.79× [6.03, 7.38] | 1.011 [0.909, 1.139] | faster |
| All 74, five rounds | 10.2225 | 11.0555 | 1.3994 | 7.30× [5.60, 9.23] | 0.925 [0.823, 0.984] | inconclusive |
| All 74, eleven rounds | 10.2387 | 10.4312 | 1.0094 | 10.14× [9.23, 11.10] | 0.982 [0.910, 1.040] | faster |
| Three offsets only | 0.9973 | 0.9923 | 0.6612 | 1.51× [1.32, 1.53] | 1.005 [0.952, 1.183] | faster |

## Quasar selection with the full schema

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| File through selection | 37.9153 | 38.0326 | 0.7369 | 51.45× [41.95, 59.11] | 0.997 [0.835, 1.079] | faster |
| Loaded columns through selection | 33.3442 | 33.6759 | 0.1211 | 275.27× [210.50, 317.44] | 0.990 [0.849, 1.064] | faster |
| Read and unpack | 4.5711 | 5.0010 | 0.6292 | 7.26× [5.98, 9.18] | 0.914 [0.737, 1.179] | inconclusive |
| Apertures | 2.0795 | 1.7790 | 0.0118 | 176.61× [121.43, 194.18] | 1.169 [0.916, 1.355] | inconclusive |
| Construct, search, filter | 31.4768 | 31.8662 | 0.1101 | 285.86× [219.57, 334.65] | 0.988 [0.845, 1.051] | faster |

The five rows share calls. Stage medians need not add up to the median total.

## Simulated catalogs supplied as text

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 rows, 6 fields | 0.6288 | 0.6263 | 0.1106 | 5.69× [4.86, 6.78] | 1.004 [0.893, 1.259] | faster |
| 100,000 rows, 2 fields | 0.5459 | 0.4908 | 0.1012 | 5.39× [3.59, 6.28] | 1.112 [0.878, 1.261] | inconclusive |
| 500,000 rows, 6 fields | 3.4146 | 3.4609 | 0.6376 | 5.36× [4.96, 6.42] | 0.987 [0.933, 1.206] | faster |
| 500,000 rows, 2 fields | 3.0526 | 2.6557 | 0.5419 | 5.63× [4.40, 6.88] | 1.149 [0.897, 1.224] | inconclusive |
| 1,500,000 rows, 6 fields | 11.7251 | 12.1980 | 2.4342 | 4.82× [3.33, 5.62] | 0.961 [0.747, 1.157] | faster |
| 1,500,000 rows, 2 fields | 7.8703 | 7.4330 | 1.7093 | 4.60× [3.38, 4.92] | 1.059 [0.864, 1.066] | inconclusive |

## Peak resident memory

Fresh single-call processes. Includes imports and workload setup, including
synthetic input construction. Linux peak RSS in MiB.

| Scope | Astropy | Rastropy |
| --- | ---: | ---: |
| Three of 74 | 538.8 | 261.8 |
| All 74, five rounds | 686.7 | 358.8 |
| All 74, eleven rounds | 687.3 | 358.9 |
| 100,000 rows, 6 fields | 199.8 | 164.0 |
| 100,000 rows, 2 fields | 194.1 | 157.9 |
| 500,000 rows, 6 fields | 446.9 | 268.0 |
| 500,000 rows, 2 fields | 412.6 | 237.1 |
| 1,500,000 rows, 6 fields | 1060.3 | 516.4 |
| 1,500,000 rows, 2 fields | 975.4 | 436.3 |

## Earlier builds, retained separately

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Original recorder, three of 74 | 4.7838 | 4.4764 | 0.6572 | 7.28× [6.70, 7.64] | 1.069 [0.942, 1.115] | inconclusive |
| Byte recorder, three of 74 | 4.8234 | 4.6242 | 0.7102 | 6.79× [5.79, 7.79] | 1.043 [0.879, 1.199] | faster |
| File through selection before mask fix | 37.3843 | 37.6073 | 0.9571 | 39.06× [24.82, 50.62] | 0.994 [0.960, 1.048] | faster |

Both all-column attempts stopped at validation before timing. Their journals
and the single differing mask flag are checked by the verifier.
