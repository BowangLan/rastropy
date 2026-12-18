# Solar fits with shared inputs

[Design](../SHARED.md) · [Code](https://github.com/BowangLan/rastropy/tree/359352548d007ea7c2c3d9d5e92e084cf229673c) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50223311605) · [Original results](../REPORT.md)

Each job runs stock, a second stock visit, the Jacobian scope and the
extended scope in one Python process. The two stock modes use the
original Astropy methods with Rastropy imported. The three jobs use
different hosts. Compare modes within a row.

## Elapsed milliseconds per invocation

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| [medium](medium.json) | Fit and residual | 1.6323 | 1.6426 | 1.6360 | 1.5981 |
| [medium](medium.json) | Evaluation | 0.1352 | 0.1354 | 0.1357 | 0.0923 |
| [medium](medium.json) | Basis matrix | 0.0960 | 0.0961 | 0.0964 | 0.0942 |
| [large](large.json) | Fit and residual | 22.5192 | 22.3935 | 22.3888 | 18.7348 |
| [large](large.json) | Evaluation | 1.6644 | 1.6385 | 1.6667 | 0.9638 |
| [large](large.json) | Basis matrix | 1.1874 | 1.1942 | 1.2152 | 1.0817 |
| [super](super.json) | Fit and residual | 376.2656 | 373.0011 | 370.9743 | 340.4249 |
| [super](super.json) | Evaluation | 36.7427 | 36.8145 | 36.4538 | 14.9612 |
| [super](super.json) | Basis matrix | 33.1578 | 32.6263 | 33.1648 | 21.3238 |

## Paired ratios and 95% bootstrap intervals

These ratios use 20 measured rounds after warmup. A ratio above one
favors the extended scope. An unstable stock repeat rules out a decision.

| Size | Task | Stock / current | Previous / current | Stock / repeat | vs stock | vs previous |
|---|---|---|---|---|---|---|
| medium | Fit and residual | 1.021× [1.019, 1.026] | 1.028× [1.020, 1.032] | 0.992× [0.984, 1.005] | Inconclusive | Inconclusive |
| medium | Evaluation | 1.464× [1.455, 1.474] | 1.471× [1.462, 1.486] | 0.997× [0.994, 1.003] | Faster | Faster |
| medium | Basis matrix | 1.018× [1.009, 1.028] | 1.023× [1.017, 1.033] | 1.001× [0.996, 1.006] | Inconclusive | Inconclusive |
| large | Fit and residual | 1.203× [1.179, 1.252] | 1.202× [1.180, 1.251] | 1.017× [0.994, 1.038] | Faster | Faster |
| large | Evaluation | 1.725× [1.710, 1.756] | 1.722× [1.703, 1.767] | 1.014× [1.001, 1.024] | Faster | Faster |
| large | Basis matrix | 1.093× [1.086, 1.123] | 1.129× [1.112, 1.156] | 1.004× [0.966, 1.042] | Faster | Faster |
| super | Fit and residual | 1.094× [1.068, 1.120] | 1.084× [1.075, 1.093] | 0.999× [0.989, 1.035] | Faster | Faster |
| super | Evaluation | 2.438× [2.361, 2.496] | 2.438× [2.378, 2.490] | 0.989× [0.976, 1.014] | Faster | Faster |
| super | Basis matrix | 1.563× [1.542, 1.582] | 1.545× [1.498, 1.580] | 1.008× [0.991, 1.034] | Faster | Faster |

## CPU milliseconds per invocation

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| medium | Fit and residual | 1.6330 | 1.6433 | 1.6365 | 1.5986 |
| medium | Evaluation | 0.1353 | 0.1354 | 0.1357 | 0.0924 |
| medium | Basis matrix | 0.0960 | 0.0962 | 0.0964 | 0.0942 |
| large | Fit and residual | 22.5116 | 22.3987 | 22.3937 | 18.7395 |
| large | Evaluation | 1.6650 | 1.6391 | 1.6665 | 0.9643 |
| large | Basis matrix | 1.1881 | 1.1949 | 1.2158 | 1.0823 |
| super | Fit and residual | 376.2431 | 372.9852 | 370.9413 | 340.4146 |
| super | Evaluation | 36.7401 | 36.8134 | 36.4498 | 14.9617 |
| super | Basis matrix | 33.1607 | 32.6289 | 33.1624 | 21.3205 |

## Peak process RSS across all modes

| Size | Processor | Peak MiB |
|---|---|---:|
| medium | Intel(R) Xeon(R) 6975P-C | 276.9 |
| large | AMD EPYC 7763 64-Core Processor | 276.6 |
| super | AMD EPYC 7763 64-Core Processor | 541.3 |
