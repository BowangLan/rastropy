# Measured results

Ratios use median elapsed times. Brackets give paired percentile bootstrap intervals.
The A/A ratio divides the first Astropy median by the second. The screen uses the
point estimate within 5% of unity. An interval leaving this range signals additional
uncertainty even on a row labeled faster. See [methods](REPORT.md).

## SDSS DR7 compressed catalog

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Three of 74 | 4.9927 | 4.5395 | 0.2233 | 22.36× [18.94, 28.71] | 1.100 [0.908, 1.371] | inconclusive |
| All 74, nine rounds | 10.7422 | 11.4325 | 1.4747 | 7.28× [6.79, 7.97] | 0.940 [0.776, 1.060] | inconclusive |
| Three offsets, default guessing | 0.9898 | 0.9818 | 0.2460 | 4.02× [3.74, 4.84] | 1.008 [0.952, 1.215] | faster |

## Quasar selection with the full schema

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| File through selection | 39.8501 | 38.7331 | 0.3969 | 100.41× [86.19, 112.80] | 1.029 [0.975, 1.074] | faster |
| Loaded columns through selection | 34.1218 | 33.8159 | 0.1385 | 246.32× [217.27, 296.92] | 1.009 [0.955, 1.062] | faster |
| Read and unpack | 4.8797 | 4.7114 | 0.2582 | 18.90× [16.26, 22.17] | 1.036 [0.950, 1.218] | faster |
| Apertures | 2.0328 | 1.9140 | 0.0167 | 121.45× [100.58, 165.43] | 1.062 [0.831, 1.203] | inconclusive |
| Construct, search, filter | 31.8540 | 31.5450 | 0.1238 | 257.34× [241.26, 315.76] | 1.010 [0.954, 1.063] | faster |

The five rows share calls. Stage medians need not add up to the median total.

## Simulated catalogs supplied as text

| Scope | Astropy s | Repeat s | Rastropy s | Speedup [95%] | A/A [95%] | Screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 rows, 6 fields | 0.6564 | 0.6537 | 0.0520 | 12.63× [11.56, 15.10] | 1.004 [0.941, 1.087] | faster |
| 100,000 rows, 2 fields | 0.5427 | 0.5295 | 0.0243 | 22.34× [18.81, 28.58] | 1.025 [0.916, 1.446] | faster |
| 500,000 rows, 6 fields | 3.4734 | 3.8619 | 0.4233 | 8.21× [7.49, 19.74] | 0.899 [0.755, 1.061] | inconclusive |
| 500,000 rows, 2 fields | 2.8017 | 3.2818 | 0.2505 | 11.18× [8.47, 17.95] | 0.854 [0.759, 1.243] | inconclusive |
| 1,500,000 rows, 6 fields | 12.5859 | 11.1499 | 0.9537 | 13.20× [10.07, 14.06] | 1.129 [0.811, 1.218] | inconclusive |
| 1,500,000 rows, 2 fields | 7.5723 | 7.7022 | 0.5154 | 14.69× [13.48, 18.69] | 0.983 [0.817, 1.138] | faster |

## Peak resident memory

Fresh single-call processes. Includes imports and workload setup, including
synthetic input construction. Linux peak RSS in MiB.

| Scope | Astropy | Rastropy |
| --- | ---: | ---: |
| Three of 74 | 540.2 | 201.5 |
| All 74, nine rounds | 687.2 | 354.1 |
| 100,000 rows, 6 fields | 199.1 | 155.3 |
| 100,000 rows, 2 fields | 193.1 | 154.8 |
| 500,000 rows, 6 fields | 444.4 | 222.3 |
| 500,000 rows, 2 fields | 413.7 | 222.2 |
| 1,500,000 rows, 6 fields | 1056.9 | 395.2 |
| 1,500,000 rows, 2 fields | 961.0 | 394.9 |
