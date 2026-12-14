# All paired measurements

Times are medians in seconds. A1 and A2 are independent calls to the
same unmodified Astropy workflow. R is the candidate. V gathers the two
columns directly and constructs one vectorized SkyCoord. In the file
tests V uses the original numeric columns after reading and sorting.
The [design and decision rules](REPORT.md#measurement-design) apply
to unrounded values. Ratios use the elapsed time of the named baseline
divided by the candidate time. Values below one favor the baseline.

| Workflow | Rounds | A1 s | A2 s | R s | V s | A1 / R [95%] | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SDSS · targets | 24 | 2.42445 | 2.63300 | 0.01746 | 0.03697 | 138.83× [128.21, 147.87] | Inconclusive (A/A) |
| SDSS · blocks | 13 | 0.95085 | 0.77501 | 0.03230 | 0.03115 | 29.44× [22.79, 33.50] | Inconclusive (A/A) |
| SDSS · from file | 9 | 1.91274 | 2.08802 | 1.15834 | 0.66529 | 1.65× [1.38, 1.98] | Inconclusive (A/A) |
| ZTF · targets | 48 | 1.19906 | 1.18431 | 0.00975 | 0.01966 | 122.98× [117.10, 134.51] | ≥100× |
| ZTF · from file | 24 | 0.41453 | 0.46837 | 0.35752 | 0.26477 | 1.16× [1.04, 1.27] | Inconclusive (A/A) |
| List · 100k | 15 | 0.23572 | 0.25671 | 0.00636 | 0.00378 | 37.04× [34.39, 47.27] | Inconclusive (A/A) |
| List · 1M | 9 | 0.46081 | 0.37717 | 0.16423 | 0.04440 | 2.81× [1.57, 5.19] | Inconclusive (A/A) |
| List · 4.19M | 7 | 1.47782 | 1.23491 | 1.91638 | 0.67501 | 0.77× [0.52, 1.37] | Inconclusive (A/A) |
| Concat · 100k | 15 | 0.05575 | 0.05330 | 0.00520 | 0.00746 | 10.73× [8.05, 12.80] | faster |
| Concat · 1M | 9 | 1.02941 | 1.03687 | 0.02974 | 0.03663 | 34.61× [32.00, 42.00] | faster |
| Concat · 4.19M | 7 | 5.20437 | 4.37366 | 0.38777 | 0.86700 | 13.42× [10.93, 25.80] | Inconclusive (A/A) |
| Stack · 100k | 15 | 0.05191 | 0.05501 | 0.00360 | 0.00609 | 14.42× [8.64, 19.47] | Inconclusive (A/A) |
| Stack · 1M | 9 | 0.95902 | 0.79957 | 0.02708 | 0.04799 | 35.41× [27.76, 43.50] | Inconclusive (A/A) |
| Stack · 4.19M | 7 | 4.28787 | 4.41717 | 0.17792 | 0.97626 | 24.10× [10.00, 34.35] | faster |

## Stability, alternative algorithm and memory

Peak memory is measured in fresh processes per implementation, including
the interpreter, inputs and results. Confidence intervals are paired
bootstrap percentiles. The A/A stability rule uses the point estimate.
Wide control intervals still limit precision.

| Workflow | A1 / A2 [95%] | V / R [95%] | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| SDSS · targets | 0.921 [0.83, 1.00] | 2.117 [1.92, 2.28] | — | — |
| SDSS · blocks | 1.227 [0.94, 1.34] | 0.964 [0.83, 1.11] | 155.9 | 152.0 |
| SDSS · from file | 0.916 [0.73, 1.03] | 0.574 [0.46, 0.69] | 159.3 | 153.0 |
| ZTF · targets | 1.012 [0.97, 1.12] | 2.016 [1.93, 2.15] | — | — |
| ZTF · from file | 0.885 [0.80, 0.99] | 0.741 [0.63, 0.81] | — | — |
| List · 100k | 0.918 [0.82, 1.24] | 0.594 [0.55, 0.73] | 145.7 | 146.5 |
| List · 1M | 1.222 [0.83, 1.28] | 0.270 [0.12, 0.83] | 210.3 | 223.6 |
| List · 4.19M | 1.197 [0.85, 2.17] | 0.352 [0.24, 0.46] | 433.4 | 495.7 |
| Concat · 100k | 1.046 [0.91, 1.30] | 1.435 [1.11, 1.76] | 141.3 | 143.0 |
| Concat · 1M | 0.993 [0.85, 1.08] | 1.232 [1.17, 2.17] | 184.1 | 184.9 |
| Concat · 4.19M | 1.190 [0.88, 1.59] | 2.236 [1.29, 4.45] | 275.0 | 331.8 |
| Stack · 100k | 0.944 [0.86, 1.17] | 1.693 [0.99, 2.26] | 141.3 | 142.7 |
| Stack · 1M | 1.199 [0.83, 1.47] | 1.772 [1.34, 2.47] | 184.1 | 184.5 |
| Stack · 4.19M | 0.971 [0.79, 1.23] | 5.487 [2.44, 7.36] | 274.8 | 331.5 |

The ZTF file row uses SkyCoord(blocks). The separate NumPy file workflow
stopped before timing when duplicate reference calls disagreed on warnings.
The two target rankings and ZTF file run omit separate memory samples.
Both SDSS block cases use the complete 105,783-row catalog. The ZTF
file case includes all 899,259 light-curve positions in a single partition.

[Audited results](AUDIT.json) · [Interactive comparison](timings.html)
