# Specutils and solar spectroscopy measurements

Times are median milliseconds. A/A compares two stock Astropy runs.
The ratio divides stock by scoped time. Peak RSS is stock / scoped in MiB.
The 21-round guide includes two PNG renders. Each seven-round solar fit
already includes Jacobian construction. The isolated Jacobian is a diagnostic.
See the [method](README.md) and [samples](measurements.json).

| Case | Samples | Stock | NumPy | Scoped | A/A | Ratio | 95% CI | RSS | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Guide | 3,827 | 338.54 | 286.01 | 283.93 | 1.027 | 1.19× | 1.11–1.26 | 180.5 / 182.4 | faster |
| Jacobian medium | 32,768 | 65.88 | 1.13 | 0.74 | 1.025 | 89.62× | 81.43–286.49 | 360.4 / 360.3 | faster |
| Fit medium | 32,768 | 178.34 | 11.59 | 10.77 | 1.355 | 16.56× | 9.76–18.33 | 362.8 / 360.4 | inconclusive |
| Jacobian large | 262,144 | 644.77 | 5.57 | 2.92 | 0.917 | 220.54× | 160.51–247.79 | 360.4 / 358.5 | inconclusive |
| Fit large | 262,144 | 1,252.57 | 81.87 | 71.97 | 0.999 | 17.40× | 14.55–22.41 | 360.5 / 360.5 | faster |
| Jacobian super | 4,057,462 | 10,084.54 | 98.41 | 39.75 | 1.010 | 253.68× | 223.40–300.67 | 1160.0 / 406.2 | faster |
| Fit super | 4,057,462 | 23,989.76 | 4,541.44 | 4,490.93 | 0.904 | 5.34× | 4.53–7.55 | 1808.6 / 1400.5 | inconclusive |
