# M17 mosaics with a bounded geometric return test

[Source](https://github.com/BowangLan/rastropy/tree/9583f7c22e246ae8dd00389f7ccc50e39abcf5b2) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50391059060) ·
[Protocol](METHOD.md) · [Assumptions and checks](PROOF.md)

Each row compares four processes per round on the same logical CPU.
Times are median seconds over eight rounds. Ratios are medians of within-round
wall-time ratios with 95% bootstrap intervals. The previous settings include
WCS header preparation, projection, mapping reuse and Rust interpolation.
Both accelerated arms use the same wheel and one worker. Current adds
`bounded_roundtrip=True`. Only the complete eight-tile guide counts as a
selected workflow. Both pass clocks are nested inside the total. A failed
stock repeat check withholds both speed claims even though the raw ratios
remain visible.

## Full elapsed time

| Input | Astropy | Repeat | Previous | Current | Astropy / current | Previous / current |
|---|---:|---:|---:|---:|---|---|
| [2 tiles](medium.json) | 1.2392 | 1.2457 | 0.6090 | 0.4096 | 3.025× [3.006, 3.047] | 1.484× [1.473, 1.497] |
| [4 tiles](large.json) | 2.8810 | 2.8843 | 1.3449 | 0.8762 | 3.316× [3.235, 3.341] | 1.511× [1.468, 1.599] |
| [8 tiles · guide](super.json) | 13.1150 | 13.0994 | 6.9163 | 5.8749 | 2.230× [2.222, 2.240] | 1.178× [1.170, 1.179] |

| Input | Astropy / repeat | Against stock | Against previous |
|---|---|---|---|
| 2 tiles | 0.996× [0.993, 1.004] | Faster | Faster |
| 4 tiles | 1.007× [0.986, 1.024] | Faster | Faster |
| 8 tiles · guide | 1.002× [0.996, 1.007] | Faster | Faster |

## First pass with new coordinates

| Input | Astropy | Repeat | Previous | Current | Astropy / current | Previous / current |
|---|---:|---:|---:|---:|---|---|
| [2 tiles](medium.json) | 0.6193 | 0.6221 | 0.5094 | 0.3105 | 1.990× [1.985, 2.008] | 1.638× [1.631, 1.651] |
| [4 tiles](large.json) | 1.4283 | 1.4303 | 1.1448 | 0.6844 | 2.097× [2.064, 2.135] | 1.646× [1.586, 1.750] |
| [8 tiles · guide](super.json) | 3.0565 | 3.0485 | 2.5802 | 1.5538 | 1.964× [1.956, 1.982] | 1.660× [1.650, 1.676] |

| Input | Astropy / repeat | Against stock | Against previous |
|---|---|---|---|
| 2 tiles | 0.998× [0.994, 1.003] | Faster | Faster |
| 4 tiles | 1.010× [0.981, 1.035] | Faster | Faster |
| 8 tiles · guide | 0.999× [0.996, 1.005] | Faster | Faster |

## Last pass with background matching

| Input | Astropy | Repeat | Previous | Current | Astropy / current | Previous / current |
|---|---:|---:|---:|---:|---|---|
| [2 tiles](medium.json) | 0.5783 | 0.5800 | 0.0362 | 0.0353 | 16.400× [15.692, 16.758] | 1.005× [0.995, 1.039] |
| [4 tiles](large.json) | 1.3714 | 1.3808 | 0.0984 | 0.0914 | 15.041× [14.750, 15.403] | 1.082× [0.969, 1.109] |
| [8 tiles · guide](super.json) | 2.9883 | 2.9880 | 0.2001 | 0.1974 | 15.151× [15.062, 15.218] | 1.013× [1.011, 1.034] |

| Input | Astropy / repeat | Against stock | Against previous |
|---|---|---|---|
| 2 tiles | 0.994× [0.992, 1.003] | Faster | Inconclusive |
| 4 tiles | 0.998× [0.979, 1.033] | Faster | Inconclusive |
| 8 tiles · guide | 1.003× [0.996, 1.009] | Faster | Inconclusive |

## CPU and memory

Each cell gives median process CPU seconds during the complete measurement
and the highest measured worker RSS in MiB. RSS includes interpreter setup
and observation of results. Each tier used a separate runner.

| Input | CPU model | Astropy | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| 2 tiles | Intel(R) Xeon(R) 6975P-C | 1.239 / 283.5 | 1.246 / 283.4 | 0.609 / 254.2 | 0.410 / 254.1 |
| 4 tiles | Intel(R) Xeon(R) 6973P-C | 2.880 / 339.5 | 2.884 / 339.8 | 1.344 / 342.0 | 0.876 / 341.9 |
| 8 tiles · guide | INTEL(R) XEON(R) PLATINUM 8573C | 13.111 / 630.7 | 13.096 / 634.2 | 6.913 / 769.6 | 5.872 / 769.6 |

## Positions checked by the bounded path per job

|Input|Positions on first pass|Grid reuses|
|---|---:|---:|
| 2 tiles | 1,052,675 | 2 |
| 4 tiles | 2,104,839 | 4 |
| 8 tiles · guide | 4,212,241 | 16 |

## Sensitivity to the number of resamples

The protocol above uses 10,000 random draws. For comparison the following
intervals count all 16,777,216 ordered resamples of the same eight rounds,
using rational ratios before rounding. Endpoints are the first values at
which the cumulative probability reaches 2.5% or 97.5%. This additional
check leaves the original estimates and decision rule in place.

|Tiles|Clock|Stock / repeat|Stock / current|Previous / current|Same decisions|
|---:|---|---|---|---|---|
| 2 | wall | 0.996× [0.993, 1.004] | 3.025× [3.006, 3.047] | 1.484× [1.473, 1.497] | Yes |
| 2 | first | 0.998× [0.994, 1.003] | 1.990× [1.985, 2.008] | 1.638× [1.631, 1.651] | Yes |
| 2 | final | 0.994× [0.992, 1.003] | 16.400× [15.692, 16.758] | 1.005× [0.995, 1.039] | Yes |
| 4 | wall | 1.007× [0.986, 1.024] | 3.316× [3.235, 3.341] | 1.511× [1.468, 1.621] | Yes |
| 4 | first | 1.010× [0.981, 1.035] | 2.097× [2.064, 2.135] | 1.646× [1.586, 1.751] | Yes |
| 4 | final | 0.998× [0.979, 1.033] | 15.041× [14.750, 15.403] | 1.082× [0.969, 1.109] | Yes |
| 8 | wall | 1.002× [0.996, 1.007] | 2.230× [2.222, 2.240] | 1.178× [1.170, 1.179] | Yes |
| 8 | first | 0.999× [0.996, 1.005] | 1.964× [1.956, 1.982] | 1.660× [1.650, 1.676] | Yes |
| 8 | final | 1.003× [0.996, 1.009] | 15.151× [15.062, 15.218] | 1.013× [1.011, 1.034] | Yes |
