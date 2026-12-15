# Astroplan lunar illumination

Each median uses ten independent processes. Times are milliseconds.
Intervals use 10,000 bootstrap samples of paired rounds. Peak RSS
is the largest worker peak in MiB. Phase time is inside total time.
The Unique arm only matches fraction values and input dates.

[Protocol](METHOD.md) · [Records](measurements.json) · [Interactive chart](results.html)

| Tier | Arm | Wall | CPU | Phase | Peak RSS | Stock / arm | 95% interval | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---|
| medium | stock | 5,004.80 | 4,990.53 | 5,000.83 | 103.6 | 1.000 | 1.000–1.000 | reference |
| medium | control | 5,144.17 | 5,096.51 | 5,140.04 | 103.6 | 0.973 | 0.884–1.061 | control |
| medium | scope | 54.51 | 54.43 | 49.30 | 132.1 | 91.816 | 58.807–109.401 | inconclusive |
| medium | local | 55.85 | 55.77 | 50.42 | 125.0 | 89.615 | 62.380–101.465 | inconclusive |
| medium | unique | 39.95 | 39.86 | 34.29 | 98.1 | 125.272 | 111.403–140.718 | different state |
| large | stock | 40,268.94 | 39,881.71 | 40,253.50 | 145.7 | 1.000 | 1.000–1.000 | reference |
| large | control | 39,663.43 | 39,522.79 | 39,647.73 | 145.6 | 1.015 | 0.988–1.045 | control |
| large | scope | 293.54 | 288.10 | 286.17 | 167.0 | 137.186 | 123.551–173.931 | clears 100× |
| large | local | 186.72 | 185.93 | 174.55 | 137.2 | 215.664 | 178.891–282.062 | clears 100× |
| large | unique | 85.86 | 85.69 | 74.39 | 101.0 | 468.989 | 333.424–506.402 | different state |
| super | stock | 482,140.09 | 480,436.98 | 481,646.19 | 524.0 | 1.000 | 1.000–1.000 | reference |
| super | control | 482,126.71 | 480,540.06 | 481,635.81 | 524.0 | 1.000 | 0.958–1.031 | control |
| super | scope | 2,629.84 | 2,623.41 | 2,596.64 | 567.9 | 183.334 | 161.457–200.239 | clears 100× |
| super | local | 928.88 | 926.45 | 899.95 | 281.5 | 519.057 | 485.844–568.240 | clears 100× |
| super | unique | 399.40 | 397.02 | 286.18 | 134.1 | 1207.164 | 829.264–1491.764 | different state |
