# All paired measurements

Times are medians in seconds. A1 and A2 are independent calls to the
same unmodified Astropy workflow. R is the candidate. V combines all queries into
one Astropy call. The last row records the superseded batch order, excluded
from the 13 primary comparisons.
The [design and decision rules](REPORT.md#measurement-design) apply
to unrounded values. Ratios use the elapsed time of the named baseline
divided by the candidate time. Values below one favor the baseline.

| Workflow | Rounds | A1 s | A2 s | R s | V s | A1 / R [95%] | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SDSS · prepared | 15 | 0.03939 | 0.04015 | 0.00926 | 0.01130 | 4.25× [3.49, 5.17] | faster |
| SDSS · file to match | 9 | 0.72743 | 0.77841 | 0.83531 | 0.68127 | 0.87× [0.57, 1.13] | A/A unstable |
| ZTF · 62 batches | 11 | 1.84063 | 1.86542 | 0.05298 | 0.03080 | 34.74× [33.33, 40.50] | faster |
| ZTF · full partition | 7 | 4.08241 | 3.99573 | 1.25528 | 1.08807 | 3.25× [2.63, 3.52] | faster |
| Mutable · medium | 15 | 0.05532 | 0.05449 | 0.01128 | 0.01536 | 4.90× [4.37, 5.13] | faster |
| Immutable · medium | 15 | 0.05380 | 0.05242 | 0.01005 | 0.01471 | 5.36× [4.05, 6.31] | faster |
| Fresh · medium | 9 | 0.13960 | 0.12634 | 0.08955 | 0.08253 | 1.56× [0.98, 2.16] | A/A unstable |
| Mutable · large | 15 | 0.36237 | 0.33639 | 0.01890 | 0.07951 | 19.17× [16.35, 20.46] | A/A unstable |
| Immutable · large | 15 | 0.31251 | 0.33421 | 0.00991 | 0.08393 | 31.52× [29.63, 37.61] | A/A unstable |
| Fresh · large | 9 | 1.34978 | 1.19301 | 1.02283 | 0.88684 | 1.32× [1.10, 1.63] | A/A unstable |
| Mutable · super | 15 | 1.18386 | 1.19425 | 0.02907 | 0.25298 | 40.73× [35.10, 44.46] | faster |
| Immutable · super | 15 | 0.98740 | 0.90051 | 0.01016 | 0.23641 | 97.21× [82.28, 111.64] | A/A unstable |
| Fresh · super | 9 | 3.20643 | 3.15703 | 1.89244 | 1.84139 | 1.69× [1.40, 2.01] | faster |
| ZTF · original order | 7 | 4.32529 | 4.89560 | 1.49125 | 1.27295 | 2.90× [2.84, 3.35] | A/A unstable |

## Stability, alternative algorithm and memory

Peak memory is measured in fresh processes per implementation, including
the interpreter, inputs and results. Confidence intervals are paired
bootstrap percentiles. The A/A stability rule uses the point estimate.
Wide control intervals still limit precision.

| Workflow | A1 / A2 [95%] | V / R [95%] | A MiB | R MiB |
| --- | ---: | ---: | ---: | ---: |
| SDSS · prepared | 0.981 [0.92, 1.10] | 1.220 [1.11, 1.50] | 157.6 | 157.7 |
| SDSS · file to match | 0.934 [0.77, 1.09] | 0.816 [0.55, 1.10] | 157.2 | 157.4 |
| ZTF · 62 batches | 0.987 [0.89, 1.25] | 0.581 [0.53, 0.65] | — | — |
| ZTF · full partition | 1.022 [0.91, 1.09] | 0.867 [0.66, 1.09] | — | — |
| Mutable · medium | 1.015 [0.93, 1.05] | 1.361 [1.23, 1.46] | 160.8 | 160.6 |
| Immutable · medium | 1.026 [0.94, 1.12] | 1.465 [1.12, 1.72] | 160.2 | 160.3 |
| Fresh · medium | 1.105 [0.86, 1.64] | 0.922 [0.57, 1.06] | 160.3 | 160.3 |
| Mutable · large | 1.077 [0.96, 1.22] | 4.207 [3.78, 4.50] | 304.6 | 304.9 |
| Immutable · large | 0.935 [0.84, 1.03] | 8.465 [7.80, 11.27] | 296.4 | 296.2 |
| Fresh · large | 1.131 [0.90, 1.24] | 0.867 [0.79, 1.05] | 296.2 | 296.2 |
| Mutable · super | 0.991 [0.86, 1.07] | 8.704 [8.10, 10.57] | 469.7 | 469.7 |
| Immutable · super | 1.096 [0.94, 1.23] | 23.274 [18.54, 27.07] | 452.9 | 453.4 |
| Fresh · super | 1.016 [0.83, 1.25] | 0.973 [0.83, 1.08] | 453.2 | 453.1 |
| ZTF · original order | 0.884 [0.62, 1.04] | 0.854 [0.75, 1.10] | — | — |

The ZTF measurements did not collect separate memory samples. The
superseded order used a 16-bit key. See the [audit](REPORT.md#ztf-group-order)
for its correction. The other controls and timing results remain unchanged.

[Audited results](AUDIT.json) · [Interactive comparison](timings.html)
