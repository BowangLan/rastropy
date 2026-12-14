# All paired measurements

Times are medians in seconds. A1 and A2 are independent calls to the
same unmodified Astropy workflow. R is the candidate. F uses the
layout-specific NumPy parser with the original Astropy operations.
The [design and decision rules](REPORT.md#measurement-design) apply
to unrounded values. Ratios use the elapsed time of the named baseline
divided by the candidate time. Values below one favor the baseline.

| Workflow | Rounds | A1 s | A2 s | R s | F s | A1 / R [95%] | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SDSS · file to match | 5 | 33.66343 | 35.19143 | 0.82190 | 5.20133 | 40.96× [40.21, 57.71] | faster |
| SDSS · Galactic cut | 5 | 29.59444 | 26.26217 | 0.21791 | 0.14556 | 135.81× [122.80, 140.72] | A/A unstable |
| Match · medium | 9 | 1.96670 | 1.98467 | 0.04649 | 0.03530 | 42.30× [36.71, 56.01] | faster |
| Match · large | 7 | 8.52054 | 8.48230 | 0.36723 | 0.28620 | 23.20× [21.42, 35.16] | faster |
| Match · super | 5 | 20.54662 | 20.61668 | 2.79590 | 2.77031 | 7.35× [6.24, 8.12] | faster |

## Stability, alternative algorithm and memory

Peak memory is measured in fresh processes per implementation, including
the interpreter, inputs and results. Confidence intervals are paired
bootstrap percentiles. The A/A stability rule uses the point estimate.
Wide control intervals still limit precision.

| Workflow | A1 / A2 [95%] | F / R [95%] | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| SDSS · file to match | 0.957 [0.93, 1.12] | 6.328 [6.05, 8.56] | 561.0 | 215.3 |
| SDSS · Galactic cut | 1.127 [0.94, 1.21] | 0.668 [0.55, 1.04] | 296.6 | 160.4 |
| Match · medium | 0.991 [0.85, 1.45] | 0.759 [0.69, 1.20] | 149.9 | 148.7 |
| Match · large | 1.005 [0.93, 1.31] | 0.779 [0.70, 0.91] | 196.3 | 189.8 |
| Match · super | 0.997 [0.80, 1.12] | 0.991 [0.73, 1.11] | 494.2 | 481.4 |

## Where the time went

This [separate diagnostic](stages.py) runs one warmup and five candidate
calls per size on CPU 1. Times are median milliseconds. A second match
reuses the same KD tree and checks its identity and every output byte.
The two matches differ in order and cache warmth as well as tree creation.
Do not subtract them to infer an isolated build time. These timings are
outside the primary paired experiment.

| Tier | Name parsing | Numeric catalog | Fresh match | Repeat match |
| --- | ---: | ---: | ---: | ---: |
| medium | 23.55 | 0.70 | 36.03 | 29.63 |
| large | 105.85 | 9.08 | 257.82 | 154.76 |
| super | 105.62 | 211.01 | 2336.60 | 734.73 |

[Raw stage times](raw/stages.json) · [Audited workflow records](AUDIT.json) ·
[Interactive comparison](timings.html)
