# Decimal MJD input and JD export

[Method](METHOD.md) · [Interactive results](results.html) · [Parity](PROOF.md)

Each time is the median elapsed milliseconds for one complete call sequence.
Ratios use the median of 12 paired rounds with 95% bootstrap intervals.
A repeat runs stock Astropy again. An unstable repeat leaves the speed unresolved.

## Direct NumPy output

| Rows and case | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [8,192 dates](medium.json) | 38.745 | 0.664 | 58.236× [56.782, 59.490] | 1.007× [0.980, 1.022] | Gain |
| [131,072 dates](large.json) | 730.905 | 6.650 | 109.750× [109.142, 110.807] | 1.003× [0.998, 1.004] | At least 100× |
| [829,357 observed dates](full.json) | 2976.780 | 25.522 | 116.738× [115.242, 117.973] | 0.999× [0.982, 1.008] | At least 100× |
| [4,146,785 dates · repeated](super.json) | 23809.026 | 196.568 | 120.952× [120.170, 121.720] | 1.003× [0.998, 1.006] | At least 100× |
| [131,072 dates · Unicode](unicode.json) | 714.640 | 9.473 | 75.657× [74.633, 76.434] | 0.996× [0.992, 1.007] | Gain |
| [829,357 dates · file I/O](file.json) | 3663.042 | 66.551 | 55.002× [54.702, 55.401] | 1.002× [0.996, 1.009] | Gain |

## Earlier output with an extra copy

| Rows and case | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [8,192 dates](first/medium.json) | 47.657 | 0.721 | 66.099× [62.662, 67.049] | 1.009× [0.979, 1.016] | Gain |
| [131,072 dates](first/large.json) | 576.252 | 5.713 | 100.730× [99.298, 102.639] | 1.003× [0.990, 1.013] | Gain |
| [829,357 observed dates](first/full.json) | 4731.408 | 43.470 | 108.892× [107.766, 109.883] | 1.004× [0.997, 1.017] | At least 100× |
| [4,146,785 dates · repeated](first/super.json) | 20011.949 | 218.086 | 91.141× [90.332, 92.268] | 1.016× [0.999, 1.026] | Gain |
| [131,072 dates · Unicode](first/unicode.json) | 452.851 | 6.846 | 66.190× [65.411, 67.282] | 1.000× [0.991, 1.004] | Gain |
| [829,357 dates · file I/O](first/file.json) | 4742.289 | 72.968 | 64.908× [64.103, 65.311] | 0.998× [0.986, 1.005] | Gain |

The first four cases use byte strings. The largest repeats the entire
column five times. The file case adds local ASCII read and write.
Hosts differ across jobs and campaigns. A difference between campaigns
cannot establish the isolated effect of eliminating a copy.

## First visit with direct output

These are single observations in milliseconds, excluded from the estimates.
The fixed order was stock, repeat stock, then scoped. The first scoped
call includes lazy imports and dispatch tracing. The interpreter and
Astropy were already running. Use these to gauge setup cost only.

| Rows and case | Stock | Repeat | Scoped |
|---|---:|---:|---:|
| 8,192 dates | 38.390 | 38.148 | 516.487 |
| 131,072 dates | 735.339 | 730.079 | 514.995 |
| 829,357 observed dates | 3048.722 | 3079.482 | 402.646 |
| 4,146,785 dates · repeated | 23852.464 | 23607.973 | 730.863 |
| 131,072 dates · Unicode | 726.658 | 714.593 | 566.960 |
| 829,357 dates · file I/O | 3702.579 | 3661.633 | 485.140 |

## CPU time and peak memory

CPU times are median milliseconds for each arm. The process high-water
mark includes all arms, warm-ups, preparation and verification.

| Output | Rows and case | Runner | Stock CPU | Scoped CPU | Peak MiB |
|---|---|---|---:|---:|---:|
| Direct | 8,192 dates | INTEL(R) XEON(R) PLATINUM 8573C | 38.749 | 0.666 | 126.7 |
| Direct | 131,072 dates | AMD EPYC 7763 64-Core Processor | 730.874 | 6.654 | 141.6 |
| Direct | 829,357 observed dates | AMD EPYC 9V45 96-Core Processor | 2976.415 | 25.528 | 278.1 |
| Direct | 4,146,785 dates · repeated | AMD EPYC 7763 64-Core Processor | 23779.716 | 196.572 | 977.0 |
| Direct | 131,072 dates · Unicode | AMD EPYC 7763 64-Core Processor | 714.588 | 9.478 | 143.2 |
| Direct | 829,357 dates · file I/O | AMD EPYC 9V74 80-Core Processor | 3662.386 | 66.551 | 302.4 |
| Earlier | 8,192 dates | AMD EPYC 7763 64-Core Processor | 47.663 | 0.724 | 126.8 |
| Earlier | 131,072 dates | AMD EPYC 9V74 80-Core Processor | 576.210 | 5.717 | 140.9 |
| Earlier | 829,357 observed dates | AMD EPYC 7763 64-Core Processor | 4728.975 | 43.475 | 279.1 |
| Earlier | 4,146,785 dates · repeated | INTEL(R) XEON(R) PLATINUM 8573C | 20004.207 | 218.095 | 978.6 |
| Earlier | 131,072 dates · Unicode | AMD EPYC 9V45 96-Core Processor | 452.850 | 6.853 | 149.5 |
| Earlier | 829,357 dates · file I/O | AMD EPYC 9V74 80-Core Processor | 4740.648 | 72.966 | 300.3 |

The verifier checks 468 visits including warm-ups. [Direct](https://github.com/BowangLan/rastropy/actions/runs/50122671684) at [fdc123d](https://github.com/BowangLan/rastropy/tree/fdc123dfdf850d76a87e79d58cb538a1bf2215db) · [Earlier](https://github.com/BowangLan/rastropy/actions/runs/50121398748) at [7087c0f](https://github.com/BowangLan/rastropy/tree/7087c0f13835cc0dc0a3b70dcd7e961f03067370) · [Direct checksums](pins.json) · [Earlier checksums](first/pins.json).
