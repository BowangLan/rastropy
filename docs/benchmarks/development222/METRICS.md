# All paired measurements

Times are medians in seconds. A1 and A2 are independent calls to the
same unmodified Astropy workflow. R is the candidate. V is a specialist vectorized ERFA
implementation. Final marks the corrected registry build. First marks
the original benchmark build. The two revisions share a Rust binary.
The [design and decision rules](REPORT.md#measurement-design) apply
to unrounded values. Ratios use the elapsed time of the named baseline
divided by the candidate time. Values below one favor the baseline.

| Workflow | Rounds | A1 s | A2 s | R s | V s | A1 / R [95%] | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Final · GOES index | 31 | 0.43942 | 0.40143 | 0.00167 | 0.01059 | 262.91× [241.02, 285.85] | A/A unstable |
| Final · FITS to peak | 13 | 0.98988 | 0.90905 | 0.11219 | 0.44146 | 8.82× [6.18, 9.22] | A/A unstable |
| Final · 100k | 15 | 1.01807 | 1.08145 | 0.00550 | 0.03640 | 185.01× [162.10, 224.31] | A/A unstable |
| Final · 1M | 9 | 11.48673 | 11.74077 | 0.06150 | 0.52027 | 186.77× [55.80, 236.13] | faster |
| First · GOES index | 31 | 0.45071 | 0.44443 | 0.00164 | 0.01025 | 274.85× [243.33, 289.46] | ≥100× |
| First · FITS to peak | 13 | 0.83898 | 0.81471 | 0.10846 | 0.48493 | 7.74× [6.96, 8.48] | faster |
| First · 100k | 15 | 1.05499 | 1.02667 | 0.00532 | 0.03581 | 198.23× [159.99, 231.73] | ≥100× |
| First · 1M | 9 | 11.73553 | 10.78650 | 0.04788 | 0.50831 | 245.11× [141.38, 262.88] | A/A unstable |
| First · 4.19M | 7 | 51.70955 | 49.91772 | 0.29119 | 4.52691 | 177.58× [142.78, 225.33] | ≥100× |

## Stability, alternative algorithm and memory

Peak memory is measured in fresh processes per implementation, including
the interpreter, inputs and results. Confidence intervals are paired
bootstrap percentiles. The A/A stability rule uses the point estimate.
Wide control intervals still limit precision.

| Workflow | A1 / A2 [95%] | V / R [95%] | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| Final · GOES index | 1.095 [1.02, 1.19] | 6.338 [5.88, 6.69] | — | — |
| Final · FITS to peak | 1.089 [0.99, 1.25] | 3.935 [2.76, 4.41] | — | — |
| Final · 100k | 0.941 [0.87, 1.11] | 6.614 [5.30, 9.39] | 155.0 | 143.1 |
| Final · 1M | 0.978 [0.94, 1.02] | 8.459 [2.33, 9.49] | 304.1 | 177.5 |
| First · GOES index | 1.014 [0.85, 1.14] | 6.249 [5.96, 6.58] | — | — |
| First · FITS to peak | 1.030 [0.92, 1.11] | 4.471 [3.79, 4.96] | — | — |
| First · 100k | 1.028 [0.74, 1.14] | 6.728 [5.44, 8.00] | 154.9 | 143.1 |
| First · 1M | 1.088 [0.97, 1.12] | 10.617 [6.37, 13.09] | 304.4 | 177.5 |
| First · 4.19M | 1.036 [0.94, 1.10] | 15.546 [9.72, 22.80] | 803.4 | 299.7 |

The GOES runs did not collect separate memory samples.
For the simulated series, V returns normalized Julian-date arrays.
For the SunPy examples it wraps the results in an Astropy Time object.
The super tier also passed a separate untimed replay on the final build.

[Audited results](AUDIT.json) · [Interactive comparison](timings.html)
