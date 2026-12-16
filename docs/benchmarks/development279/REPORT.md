# Solar reprojection and disk geometry

Measured [3095f1d](https://github.com/BowangLan/rastropy/commit/3095f1d12cfa49ceea44b6f02e8a21094424ca5c) on INTEL(R) XEON(R) PLATINUM 8573C with 4 logical CPUs in the affinity set. Python 3.12.16, SunPy 8.0.1, Astropy 7.2.4.

All 55 processes matched the selected reference observations on all four cases.
The [schedule and decisions](METHOD.md) reserve the first five processes
for correctness. The remaining ten rounds contribute paired timing ratios.
An unstable stock/control comparison makes that endpoint inconclusive.
Intervals are 95% bootstrap estimates. Ratios above one favor the second arm.

| Case | Numerator / denominator | Median | Interval | Decision |
|---|---|---:|---:|---|
| gallery | stock / current | 1.732× | 1.724–1.743 | Gain |
| gallery | stock / serial | 1.514× | 1.507–1.525 | Gain |
| gallery | previous / current | 1.192× | 1.179–1.209 | Gain |
| gallery | serial / current | 1.146× | 1.132–1.150 | Gain |
| gallery | stock / control | 0.996× | 0.993–1.002 | Stable |
| medium | stock / current | 1.225× | 1.207–1.354 | Gain |
| medium | stock / serial | 1.107× | 1.088–1.116 | Gain |
| medium | previous / current | 1.207× | 1.195–1.344 | Gain |
| medium | serial / current | 1.120× | 1.095–1.186 | Gain |
| medium | stock / control | 1.009× | 0.985–1.032 | Stable |
| large | stock / current | 1.246× | 1.223–1.317 | Gain |
| large | stock / serial | 1.123× | 1.112–1.138 | Gain |
| large | previous / current | 1.235× | 1.228–1.294 | Gain |
| large | serial / current | 1.107× | 1.097–1.142 | Gain |
| large | stock / control | 1.000× | 0.984–1.017 | Stable |
| super | stock / current | 1.276× | 1.261–1.291 | Gain |
| super | stock / serial | 1.140× | 1.131–1.151 | Gain |
| super | previous / current | 1.269× | 1.247–1.297 | Gain |
| super | serial / current | 1.118× | 1.108–1.133 | Gain |
| super | stock / control | 1.009× | 1.002–1.018 | Stable |

## Resource cost

Stock and control are independent Astropy processes. Previous is the preceding
revision. Serial requests one worker. Current requests up to four. Median wall
and process CPU times are in seconds. CPU/wall is the median of the individual
ratios. Peak RSS is the largest high water mark in MiB, including earlier cases
in the process. Process startup and result verification are outside the clock.

| Case | Arm | Wall | CPU | CPU/wall | Peak RSS |
|---|---|---:|---:|---:|---:|
| gallery | stock | 8.2014 | 8.1995 | 1.000 | 694.5 |
| gallery | control | 8.2145 | 8.2107 | 1.000 | 694.6 |
| gallery | previous | 5.6439 | 5.6434 | 1.000 | 674.2 |
| gallery | serial | 5.4071 | 5.4052 | 1.000 | 673.8 |
| gallery | current | 4.7194 | 6.5109 | 1.381 | 678.5 |
| medium | stock | 0.3589 | 0.3582 | 1.000 | 694.5 |
| medium | control | 0.3532 | 0.3532 | 1.000 | 694.6 |
| medium | previous | 0.3535 | 0.3534 | 1.000 | 674.2 |
| medium | serial | 0.3234 | 0.3234 | 1.000 | 673.8 |
| medium | current | 0.2901 | 0.3619 | 1.249 | 678.5 |
| large | stock | 1.4082 | 1.4081 | 1.000 | 694.5 |
| large | control | 1.4036 | 1.4031 | 1.000 | 694.6 |
| large | previous | 1.3921 | 1.3914 | 1.000 | 674.2 |
| large | serial | 1.2487 | 1.2475 | 0.999 | 673.8 |
| large | current | 1.1278 | 1.4078 | 1.249 | 678.5 |
| super | stock | 5.4801 | 5.4777 | 1.000 | 694.5 |
| super | control | 5.4299 | 5.4289 | 1.000 | 694.6 |
| super | previous | 5.4309 | 5.4278 | 1.000 | 674.2 |
| super | serial | 4.8040 | 4.8015 | 1.000 | 673.8 |
| super | current | 4.2923 | 5.4219 | 1.262 | 678.5 |

## Checked observations

Gallery counts give NaNs in the input and the two reprojections in order.
Grid counts give finite subpixel samples and observed pixels with coverage.
Calls are from the current build in the unscored round. Warnings exclude
preparation. Full hashes and ordered warnings are in the [records](measurements.json).

| Case | Counts | Rust calls | Delegations | Warnings | Output SHA-256 prefix |
|---|---|---:|---:|---:|---|
| gallery | 0, 696287, 505651 | 308 | 1443 | 1 | `ba0de9baa7900c53` |
| medium | 486416, 486416 | 8 | 26 | 0 | `7a84a8c34ad4cd19` |
| large | 1945594, 487167 | 32 | 24 | 0 | `7ba6985ba29f920e` |
| super | 7782281, 487558 | 128 | 96 | 2 | `6d069b3215518d6b` |
