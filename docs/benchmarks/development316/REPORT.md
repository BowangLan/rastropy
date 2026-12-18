# Spectroscopy measurements

[Protocol](METHOD.md) · [Timed revision](https://github.com/BowangLan/rastropy/tree/2889830d66810e89ed38492af312e6c61146c807) ·
[Four hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50222376772) · [Parity limits](PROOF.md)

## Elapsed milliseconds

Each row gives medians per invocation. Stock and repeat use unmodified
Astropy. Previous enables the nonlinear Jacobian. Current adds polynomial
values and direct basis matrices on the same wheel. The SDSS guide
includes two PNGs. Solar fits include subtraction. The last two
operations for each size are separate measurements of a prepared model.

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](guide.json) | SDSS guide | 163.4852 | 160.3950 | 140.6030 | 140.9751 |
| [medium](medium.json) | Fit and residual | 1.8504 | 1.5840 | 1.6177 | 1.5739 |
| [medium](medium.json) | Evaluation | 0.1314 | 0.1294 | 0.1343 | 0.0894 |
| [medium](medium.json) | Basis matrix | 0.0865 | 0.0800 | 0.0960 | 0.0889 |
| [large](large.json) | Fit and residual | 14.1452 | 14.1086 | 13.9332 | 12.5446 |
| [large](large.json) | Evaluation | 0.9940 | 1.0012 | 0.9852 | 0.7084 |
| [large](large.json) | Basis matrix | 0.6807 | 0.6859 | 0.6736 | 0.7092 |
| [super](super.json) | Fit and residual | 373.1714 | 352.1029 | 371.3484 | 328.3355 |
| [super](super.json) | Evaluation | 32.9184 | 32.7607 | 32.5769 | 13.7787 |
| [super](super.json) | Basis matrix | 29.3261 | 27.9755 | 27.9295 | 19.5916 |

## Paired ratios and 95% bootstrap intervals

Each size ran on one logical CPU. The guide has 32 paired rounds and
each solar cut has 12. A ratio above one favors the current scope.
Each decision requires a stable stock repeat. For an unstable control
the raw estimate is descriptive only.

| Size | Task | Stock / current | Previous / current | Stock / repeat | vs stock | vs previous |
|---|---|---|---|---|---|---|
| guide | SDSS guide | 1.162× [1.151, 1.171] | 0.996× [0.993, 1.001] | 1.020× [1.010, 1.028] | Faster | Inconclusive |
| medium | Fit and residual | 1.180× [1.173, 1.197] | 1.029× [1.023, 1.040] | 1.177× [1.167, 1.202] | Unstable control | Unstable control |
| medium | Evaluation | 1.468× [1.452, 1.478] | 1.505× [1.495, 1.510] | 1.016× [1.007, 1.020] | Faster | Faster |
| medium | Basis matrix | 0.975× [0.970, 0.976] | 1.080× [1.072, 1.085] | 1.079× [1.077, 1.088] | Unstable control | Unstable control |
| large | Fit and residual | 1.121× [1.091, 1.140] | 1.117× [1.081, 1.130] | 0.997× [0.974, 1.007] | Faster | Faster |
| large | Evaluation | 1.410× [1.381, 1.419] | 1.378× [1.348, 1.409] | 0.996× [0.981, 1.018] | Faster | Faster |
| large | Basis matrix | 0.959× [0.923, 0.976] | 0.950× [0.937, 0.956] | 1.004× [0.936, 1.026] | Unstable control | Unstable control |
| super | Fit and residual | 1.136× [1.128, 1.140] | 1.129× [1.124, 1.144] | 1.060× [1.052, 1.063] | Unstable control | Unstable control |
| super | Evaluation | 2.396× [2.382, 2.404] | 2.357× [2.337, 2.400] | 1.004× [0.998, 1.013] | Faster | Faster |
| super | Basis matrix | 1.492× [1.469, 1.508] | 1.423× [1.412, 1.431] | 1.043× [1.023, 1.053] | Unstable control | Unstable control |

## CPU milliseconds

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| guide | SDSS guide | 163.4878 | 160.3871 | 140.6123 | 140.9209 |
| medium | Fit and residual | 1.8508 | 1.5844 | 1.6177 | 1.5750 |
| medium | Evaluation | 0.1314 | 0.1295 | 0.1343 | 0.0894 |
| medium | Basis matrix | 0.0865 | 0.0801 | 0.0961 | 0.0890 |
| large | Fit and residual | 14.1505 | 14.1145 | 13.9383 | 12.5504 |
| large | Evaluation | 0.9947 | 1.0018 | 0.9858 | 0.7090 |
| large | Basis matrix | 0.6814 | 0.6866 | 0.6741 | 0.7098 |
| super | Fit and residual | 373.1688 | 352.0989 | 371.3295 | 328.3236 |
| super | Evaluation | 32.9213 | 32.7635 | 32.5772 | 13.7790 |
| super | Basis matrix | 29.3290 | 27.9784 | 27.9325 | 19.5906 |

## Peak process memory in MiB

Each peak covers all tasks in that process, including warmup and validation.

| Size | CPU | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| guide | AMD EPYC 7763 64-Core Processor | 201.7 | 201.6 | 208.1 | 208.0 |
| medium | Intel(R) Xeon(R) 6975P-C | 277.4 | 277.4 | 277.4 | 277.4 |
| large | AMD EPYC 9V45 96-Core Processor | 277.1 | 277.1 | 277.1 | 277.1 |
| super | AMD EPYC 7763 64-Core Processor | 532.2 | 532.1 | 541.2 | 510.4 |
