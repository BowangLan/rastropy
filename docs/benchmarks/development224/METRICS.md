# All paired measurements

Times are medians in seconds. A1 and A2 are independent calls to the
same unmodified Astropy workflow. R is the candidate. V uses
one explicit ICRS frame for direct columns and constructs one vectorized
SkyCoord for all group cases. V uses NumPy loadtxt in both file cases.
The [design and decision rules](REPORT.md#measurement-design) apply
to unrounded values. Ratios use the elapsed time of the named baseline
divided by the candidate time. Values below one favor the baseline.

| Workflow | Rounds | A1 s | A2 s | R s | V s | A1 / R [95%] | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SDSS · rank | 48 | 0.56164 | 0.55546 | 0.00734 | 0.01067 | 76.49× [71.94, 83.08] | faster |
| SDSS · Table.read | 11 | 7.07189 | 6.93022 | 0.47348 | 0.65015 | 14.94× [10.99, 18.63] | faster |
| SDSS · loadtxt | 13 | 1.94987 | 2.14733 | 0.81081 | 0.62492 | 2.40× [2.08, 2.61] | Inconclusive (A/A) |
| SDSS · prepared | 15 | 0.85711 | 0.68933 | 0.02531 | 0.02772 | 33.87× [28.09, 41.32] | Inconclusive (A/A) |
| Float64 · 100k | 19 | 0.00373 | 0.00358 | 0.00101 | 0.00118 | 3.69× [1.64, 4.12] | faster |
| Float64 · 1M | 15 | 0.07441 | 0.05687 | 0.01064 | 0.02029 | 6.99× [5.02, 15.34] | Inconclusive (A/A) |
| Float64 · 4.19M | 11 | 0.51912 | 0.54824 | 0.19914 | 0.22564 | 2.61× [1.78, 3.34] | Inconclusive (A/A) |
| Float32 · 100k | 19 | 0.00142 | 0.00140 | 0.00087 | 0.00099 | 1.64× [1.50, 1.92] | faster |
| Float32 · 1M | 15 | 0.00857 | 0.00772 | 0.00351 | 0.00450 | 2.44× [2.03, 3.34] | Inconclusive (A/A) |
| Float32 · 4.19M | 11 | 0.15771 | 0.15316 | 0.05441 | 0.08793 | 2.90× [2.47, 4.06] | faster |
| List · 100k | 19 | 0.25123 | 0.28068 | 0.00374 | 0.00405 | 67.23× [60.62, 86.14] | Inconclusive (A/A) |
| List · 1M | 15 | 0.46110 | 0.41391 | 0.04839 | 0.09061 | 9.53× [8.35, 11.14] | Inconclusive (A/A) |
| List · 4.19M | 11 | 1.15272 | 1.06507 | 0.23307 | 0.63212 | 4.95× [4.42, 5.58] | Inconclusive (A/A) |
| Build list · 100k | 19 | 0.39576 | 0.36876 | 0.05631 | 0.00173 | 7.03× [6.09, 8.78] | Inconclusive (A/A) |
| Build list · 1M | 15 | 0.72284 | 0.68467 | 0.13314 | 0.07528 | 5.43× [4.43, 6.93] | Inconclusive (A/A) |
| Build list · 4.19M | 11 | 1.45392 | 1.65364 | 0.41587 | 0.51468 | 3.50× [2.40, 4.27] | Inconclusive (A/A) |

## Stability, alternative algorithm and memory

Peak memory is measured in fresh processes per implementation, including
the interpreter, inputs and results. Confidence intervals are paired
bootstrap percentiles. The A/A stability rule uses the point estimate.
Wide control intervals still limit precision.

| Workflow | A1 / A2 [95%] | V / R [95%] | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| SDSS · rank | 1.011 [0.95, 1.09] | 1.453 [1.38, 1.57] | — | — |
| SDSS · Table.read | 1.020 [0.87, 1.22] | 1.373 [1.02, 1.83] | 545.2 | 205.5 |
| SDSS · loadtxt | 0.908 [0.82, 1.06] | 0.771 [0.69, 1.04] | 159.1 | 153.4 |
| SDSS · prepared | 1.243 [0.97, 1.51] | 1.095 [0.98, 1.35] | 159.1 | 152.9 |
| Float64 · 100k | 1.042 [0.53, 2.12] | 1.169 [0.62, 3.07] | 144.4 | 142.1 |
| Float64 · 1M | 1.308 [0.77, 2.92] | 1.906 [1.76, 3.01] | 194.3 | 169.6 |
| Float64 · 4.19M | 0.947 [0.80, 1.38] | 1.133 [0.70, 1.72] | 367.7 | 267.8 |
| Float32 · 100k | 1.016 [0.91, 1.20] | 1.145 [1.05, 1.25] | 142.6 | 141.6 |
| Float32 · 1M | 1.110 [0.84, 1.47] | 1.284 [1.10, 1.46] | 174.2 | 166.1 |
| Float32 · 4.19M | 1.030 [0.77, 1.30] | 1.616 [1.38, 1.88] | 255.9 | 235.1 |
| List · 100k | 0.895 [0.73, 1.19] | 1.084 [1.00, 1.17] | 147.4 | 144.1 |
| List · 1M | 1.114 [0.79, 1.26] | 1.873 [1.66, 2.50] | 225.5 | 199.4 |
| List · 4.19M | 1.082 [0.77, 1.33] | 2.712 [2.27, 2.82] | 497.2 | 394.9 |
| Build list · 100k | 1.073 [0.95, 1.23] | 0.031 [0.03, 0.04] | 147.6 | 144.2 |
| Build list · 1M | 1.056 [0.82, 1.37] | 0.565 [0.47, 0.74] | 225.5 | 199.4 |
| Build list · 4.19M | 0.879 [0.74, 1.33] | 1.238 [0.85, 1.40] | 497.4 | 394.6 |

## Previous wheel diagnostic

On 4,194,304 prepared positions, A1 took 0.68970 s,
A2 took 0.96065 s, the previous wheel took
1.54411 s and the current wheel took 0.04842 s.
The two processes gave A1 / A2 = 0.718 [0.60, 0.84].
The previous / current ratio of 31.89×
[16.59, 35.84] is **inconclusive** given that
baseline difference. This diagnostic is separate from the 16 cases above.

[Audited results](AUDIT.json) · [Interactive comparison](timings.html)
