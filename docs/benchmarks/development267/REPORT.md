# CCDProc reduction measurements

Runtime columns show medians in milliseconds. Single uses one SciPy median.
A/A is the first stock median divided by the second. The speed ratio divides
the first by the scoped median. Peak process RSS is stock / scoped in MiB.
The guide includes all 31 statements in each call. The LFC pipeline uses seven
rounds at each size. See [method](README.md) and [paired samples](measurements.json).

| Case | Pixels | Stock | Single | Scoped | A/A | Ratio | 95% CI | RSS | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Guide (7 rounds) | 23,200 | 166.12 | — | 46.21 | 1.089 | 3.59× | 2.82–4.70 | 131.8 / 133.2 | inconclusive |
| Guide (31 rounds) | 23,200 | 156.33 | — | 45.82 | 1.034 | 3.41× | 3.08–3.72 | 131.6 / 132.8 | faster |
| LFC medium | 278,528 | 1,447.19 | 688.47 | 60.73 | 0.991 | 23.83× | 15.45–25.80 | 167.9 / 168.0 | faster |
| LFC large | 2,408,448 | 13,219.83 | 6,865.26 | 1,195.54 | 1.001 | 11.06× | 10.56–14.73 | 412.3 / 413.1 | faster |
| LFC super | 8,586,240 | 49,705.98 | 27,143.85 | 5,169.07 | 1.018 | 9.62× | 6.27–10.75 | 1137.9 / 1138.7 | faster |
