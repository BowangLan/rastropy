# Shared grids and ordered densities

Current build `96c07897e5f2b8b5b7d4a09a2e0ab3b204eb8c93`. Previous build `a13bf974ec0cd4f4bd0a30e4d419d7f9255328ae`.
Each job alternated five configurations in ten paired rounds after a
separate audit. Stock and control run the unmodified packages. Previous
and serial run the same ensemble scope on one CPU with the old and
current builds respectively. Parallel runs the current build on several CPUs.

The first table for each boundary gives median elapsed seconds. Ratios
are medians of within-round ratios with 95% percentile intervals from
10,000 paired resamples. Comparisons with an unstable stock/control
interval are inconclusive at that boundary. Only stock / serial for
the complete notebook can qualify for the project vote. See the
[protocol](METHOD.md) for exclusions and decision thresholds.

## Complete workflow

Includes scope setup and exit, simulation and rendering or file parsing.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 182.18697 | 181.73451 | 3.43206 | 1.75053 | 1.27764 |
| J1206 · 67,570 samples | 0.55577 | 0.54889 | 0.07739 | 0.06975 | 0.06770 |
| RXJ1131 · 500,000 samples | 2.09513 | 2.08476 | 0.58390 | 0.47498 | 0.21347 |
| PG 1115 · 3,626,960 samples | 2.79318 | 2.84278 | 1.18267 | 0.92503 | 0.74694 |

| Task | Comparison | Speedup [95% interval] | Assessment |
|---|---:|---:|---:|
| Three-lens notebook | stock / serial | 104.280× [103.104, 105.081] | At least 100× |
| Three-lens notebook | previous / serial | 1.964× [1.960, 1.966] | Faster |
| Three-lens notebook | stock / parallel | 141.456× [140.807, 143.736] | At least 100× |
| Three-lens notebook | serial / parallel | 1.368× [1.352, 1.375] | Faster |
| Three-lens notebook | stock / control | 1.000× [0.989, 1.003] | Stable |
| J1206 · 67,570 samples | stock / serial | 7.926× [7.850, 8.081] | Faster |
| J1206 · 67,570 samples | previous / serial | 1.110× [1.092, 1.122] | Faster |
| J1206 · 67,570 samples | stock / parallel | 8.222× [8.161, 8.288] | Faster |
| J1206 · 67,570 samples | serial / parallel | 1.033× [1.026, 1.046] | Inconclusive |
| J1206 · 67,570 samples | stock / control | 1.006× [0.998, 1.019] | Stable |
| RXJ1131 · 500,000 samples | stock / serial | 4.407× [4.393, 4.432] | Faster |
| RXJ1131 · 500,000 samples | previous / serial | 1.216× [1.192, 1.244] | Faster |
| RXJ1131 · 500,000 samples | stock / parallel | 9.816× [9.544, 9.964] | Faster |
| RXJ1131 · 500,000 samples | serial / parallel | 2.231× [2.149, 2.284] | Faster |
| RXJ1131 · 500,000 samples | stock / control | 1.006× [0.994, 1.010] | Stable |
| PG 1115 · 3,626,960 samples | stock / serial | 3.004× [2.921, 3.115] | Faster |
| PG 1115 · 3,626,960 samples | previous / serial | 1.269× [1.240, 1.294] | Faster |
| PG 1115 · 3,626,960 samples | stock / parallel | 3.764× [3.687, 3.842] | Faster |
| PG 1115 · 3,626,960 samples | serial / parallel | 1.263× [1.218, 1.293] | Faster |
| PG 1115 · 3,626,960 samples | stock / control | 0.987× [0.975, 1.011] | Stable |

## Sampling or scan after parsing

Notebook sampling cell or scan after parsing, including scan scope exit.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 182.06861 | 181.61348 | 3.29859 | 1.61753 | 1.14275 |
| J1206 · 67,570 samples | 0.51117 | 0.50492 | 0.01726 | 0.00939 | 0.00690 |
| RXJ1131 · 500,000 samples | 1.87134 | 1.86148 | 0.30437 | 0.21203 | 0.08623 |
| PG 1115 · 3,626,960 samples | 2.33455 | 2.35779 | 0.69244 | 0.43638 | 0.27139 |

| Task | Comparison | Speedup [95% interval] | Assessment |
|---|---:|---:|---:|
| Three-lens notebook | stock / serial | 112.727× [111.372, 113.721] | At least 100× |
| Three-lens notebook | previous / serial | 2.043× [2.037, 2.045] | Faster |
| Three-lens notebook | stock / parallel | 158.230× [157.141, 160.827] | At least 100× |
| Three-lens notebook | serial / parallel | 1.412× [1.399, 1.421] | Faster |
| Three-lens notebook | stock / control | 1.000× [0.989, 1.003] | Stable |
| J1206 · 67,570 samples | stock / serial | 54.185× [52.279, 55.186] | Faster |
| J1206 · 67,570 samples | previous / serial | 1.835× [1.771, 1.862] | Faster |
| J1206 · 67,570 samples | stock / parallel | 74.234× [72.276, 76.156] | Faster |
| J1206 · 67,570 samples | serial / parallel | 1.371× [1.309, 1.469] | Faster |
| J1206 · 67,570 samples | stock / control | 1.007× [0.993, 1.019] | Stable |
| RXJ1131 · 500,000 samples | stock / serial | 8.836× [8.664, 8.893] | Faster |
| RXJ1131 · 500,000 samples | previous / serial | 1.421× [1.416, 1.456] | Faster |
| RXJ1131 · 500,000 samples | stock / parallel | 21.642× [20.637, 22.397] | Faster |
| RXJ1131 · 500,000 samples | serial / parallel | 2.474× [2.327, 2.555] | Faster |
| RXJ1131 · 500,000 samples | stock / control | 1.005× [0.993, 1.010] | Stable |
| PG 1115 · 3,626,960 samples | stock / serial | 5.329× [5.061, 5.407] | Faster |
| PG 1115 · 3,626,960 samples | previous / serial | 1.580× [1.525, 1.617] | Faster |
| PG 1115 · 3,626,960 samples | stock / parallel | 8.667× [8.467, 8.804] | Faster |
| PG 1115 · 3,626,960 samples | serial / parallel | 1.636× [1.587, 1.719] | Faster |
| PG 1115 · 3,626,960 samples | stock / control | 0.990× [0.975, 1.014] | Stable |

## Resources

Median CPU seconds summed over all threads during the full workflow.
Parentheses give maximum process RSS in MiB including setup and audit.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 182.1592 (344.0) | 181.7098 (343.8) | 3.4300 (340.8) | 1.7498 (340.8) | 3.5200 (340.9) |
| J1206 · 67,570 samples | 0.5557 (306.4) | 0.5488 (306.2) | 0.0774 (305.9) | 0.0697 (305.9) | 0.0746 (305.8) |
| RXJ1131 · 500,000 samples | 0.9960 (333.7) | 0.9942 (333.6) | 0.2726 (334.4) | 0.2260 (334.3) | 0.2369 (334.1) |
| PG 1115 · 3,626,960 samples | 2.7928 (548.8) | 2.8405 (548.6) | 1.1824 (553.2) | 0.9249 (553.3) | 0.9860 (553.2) |

The five configuration columns below show median process CPU time
divided by elapsed time. A low fraction can indicate waiting or CPU
contention. Multiple threads can give ratios above one. The last two
columns compare paired process CPU times on one CPU. These diagnostics
do not enter the elapsed-time decision.

| Task | Stock | Control | Previous | Serial | Parallel | Stock / serial CPU | Previous / serial CPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| Three-lens notebook | 0.9999 | 0.9999 | 0.9999 | 0.9999 | 2.7541 | 104.2700× | 1.9644× |
| J1206 · 67,570 samples | 0.9999 | 0.9999 | 1.0000 | 1.0000 | 1.1015 | 7.9264× | 1.1102× |
| RXJ1131 · 500,000 samples | 0.4755 | 0.4761 | 0.4736 | 0.4760 | 1.1087 | 4.4045× | 1.2131× |
| PG 1115 · 3,626,960 samples | 0.9998 | 0.9994 | 0.9998 | 0.9999 | 1.3230 | 3.0026× | 1.2690× |

Width is the number of simultaneous density queries the current
build supports on the job host. Short chunks and extreme tails can
still use the scalar implementation.

| Task | CPU model | Single CPU | Parallel CPUs | Width |
|---|---:|---:|---:|---:|
| Three-lens notebook | AMD EPYC 9V74 80-Core Processor | 0 | 0, 1, 2, 3 | 8 |
| J1206 · 67,570 samples | AMD EPYC 7763 64-Core Processor | 0 | 0, 1, 2, 3 | 4 |
| RXJ1131 · 500,000 samples | INTEL(R) XEON(R) PLATINUM 8573C | 0 | 0, 1, 2, 3 | 8 |
| PG 1115 · 3,626,960 samples | AMD EPYC 9V45 96-Core Processor | 0 | 0, 1, 2, 3 | 8 |

## How much time is available for the inner stage?

For each round subtract the serial time outside the inner clock from
1% of stock elapsed time. A negative remainder means that even a free
inner stage would miss 100× if the other stages stayed fixed.
Columns give separate medians in milliseconds and the count of negative
remainders across ten rounds.

| Task | Target | Outside | Inner | Remaining | Negative / 10 |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 1821.870 | 131.991 | 1617.527 | 1689.559 | 0 |
| J1206 · 67,570 samples | 5.558 | 60.374 | 9.392 | -54.819 | 10 |
| RXJ1131 · 500,000 samples | 20.951 | 262.825 | 212.029 | -241.898 | 10 |
| PG 1115 · 3,626,960 samples | 27.932 | 483.081 | 436.379 | -455.263 | 10 |

## Independent numerical check

Maximum absolute differences from [separate integration and extended
precision summation](../development297/science.py) over the 32 proposals
per chain. Each job also requires exact agreement between all five
configurations on the recorded observations.

| Lens | Hubble constant | Log density |
|---|---:|---:|
| J1206 · 67,570 samples | 0 | 3.19744e-14 |
| RXJ1131 · 500,000 samples | 0 | 1.74083e-13 |
| PG 1115 · 3,626,960 samples | 0 | 4.33431e-13 |

## Stock observations across hosted runs

Compare the two unmodified stock audits from this and the
[previous experiment](../development297/README.md). The table
counts changed log probabilities, the maximum separation in
binary64 steps and the largest absolute difference. These comparisons
span separate jobs. The within-job equality checks remain exact.

| Task | Changed | Steps | Absolute |
|---|---:|---:|---:|
| Three-lens notebook | 0 | 0 | 0.0 |
| J1206 · 67,570 samples | 0 | 0 | 0.0 |
| RXJ1131 · 500,000 samples | 0 | 0 | 0.0 |
| PG 1115 · 3,626,960 samples | 0 | 0 | 0.0 |
