# SDSS DR7 target lookup by name

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50308646060) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/bd7614fbe2a9abee424a482dd67bf04e6d700c9a) ·
[Protocol](METHOD.md) · [Parity](PROOF.md)

Each arm has 48 timed visits per size. Times are medians in milliseconds.
Speedups use the ratio within each round. The 95% bootstrap intervals
hold the four hosts fixed. Noisy repeat means the stock comparison missed
the stability threshold. The three clocks are nested. Selection includes
lookup. The FITS job also includes both file operations and indexing.
The last two sizes request the same 105,783 names. Each returns one or
five measurements per name.

## Elapsed time

| Rows | Task | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|
| 10,000 | Find positions | 255.958 | 280.820 | 1.799 | 136.849× [135.275, 137.599] | 0.998× [0.993, 1.003] | Faster |
| 10,000 | Select rows | 266.897 | 292.068 | 12.421 | 22.001× [21.371, 22.186] | 0.998× [0.993, 1.003] | Faster |
| 10,000 | FITS to FITS | 276.903 | 303.532 | 22.333 | 12.427× [12.395, 12.483] | 0.998× [0.993, 1.002] | Faster |
| 105,783 | Find positions | 2703.043 | 2707.934 | 27.682 | 97.097× [96.691, 97.886] | 0.999× [0.996, 1.004] | Faster |
| 105,783 | Select rows | 2861.525 | 2848.824 | 171.210 | 17.231× [17.070, 17.385] | 0.998× [0.994, 1.005] | Faster |
| 105,783 | FITS to FITS | 2895.005 | 2881.802 | 202.284 | 14.508× [14.374, 14.696] | 0.998× [0.994, 1.005] | Faster |
| 528,915 | Find positions | 2832.635 | 2838.159 | 94.393 | 33.163× [32.921, 33.548] | 0.999× [0.995, 1.003] | Faster |
| 528,915 | Select rows | 3598.795 | 3611.697 | 853.614 | 4.333× [4.301, 4.373] | 0.998× [0.996, 1.001] | Faster |
| 528,915 | FITS to FITS | 3759.279 | 3776.312 | 1020.343 | 3.735× [3.716, 3.797] | 0.998× [0.995, 1.001] | Faster |

## Process CPU time

| Rows | Task | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|
| 10,000 | Find positions | 255.862 | 279.038 | 1.798 | 136.858× [135.295, 137.617] | 0.998× [0.993, 1.003] | Faster |
| 10,000 | Select rows | 266.802 | 291.450 | 12.421 | 22.008× [21.369, 22.185] | 0.999× [0.993, 1.003] | Faster |
| 10,000 | FITS to FITS | 276.805 | 301.699 | 22.332 | 12.427× [12.395, 12.486] | 0.998× [0.993, 1.002] | Faster |
| 105,783 | Find positions | 2702.868 | 2707.715 | 27.675 | 97.114× [96.706, 97.880] | 0.999× [0.996, 1.004] | Faster |
| 105,783 | Select rows | 2861.330 | 2848.593 | 171.193 | 17.232× [17.059, 17.386] | 0.998× [0.994, 1.004] | Faster |
| 105,783 | FITS to FITS | 2894.810 | 2881.572 | 202.267 | 14.508× [14.361, 14.695] | 0.998× [0.994, 1.005] | Faster |
| 528,915 | Find positions | 2832.463 | 2837.990 | 94.387 | 33.141× [32.918, 33.554] | 0.999× [0.995, 1.003] | Faster |
| 528,915 | Select rows | 3597.462 | 3610.708 | 851.874 | 4.333× [4.301, 4.373] | 0.998× [0.996, 1.001] | Faster |
| 528,915 | FITS to FITS | 3757.520 | 3775.317 | 1019.349 | 3.735× [3.716, 3.795] | 0.998× [0.995, 1.001] | Faster |

## Where the file job spends its time

For each visit subtract the two adjacent elapsed clocks before taking
medians. The last column gives the median share of that visit's time
spent gathering rows. These descriptive component medians need not add
to the median job time.

| Rows | Arm | Name lookup (ms) | Gather rows (ms) | Files and index (ms) | Gather share |
|---:|---|---:|---:|---:|---:|
| 10,000 | Astropy | 255.958 | 11.194 | 10.408 | 4.0% |
| 10,000 | Repeat | 280.820 | 11.216 | 10.172 | 3.9% |
| 10,000 | Rastropy | 1.799 | 10.529 | 9.925 | 47.1% |
| 105,783 | Astropy | 2703.043 | 142.306 | 30.326 | 4.7% |
| 105,783 | Repeat | 2707.934 | 142.766 | 31.266 | 4.7% |
| 105,783 | Rastropy | 27.682 | 143.722 | 30.776 | 72.5% |
| 528,915 | Astropy | 2832.635 | 768.435 | 143.347 | 20.0% |
| 528,915 | Repeat | 2838.159 | 790.406 | 143.240 | 20.1% |
| 528,915 | Rastropy | 94.393 | 769.576 | 148.826 | 76.3% |

## Hosts

Each cell gives the median elapsed milliseconds for stock, stock
repeat and Rastropy on this host. Peak RSS in MiB is the process
high-water mark for a size, including preparation and output checks.

### [Host 0](host0.json) · INTEL(R) XEON(R) PLATINUM 8573C

| Rows | Find positions | Select rows | FITS job | Peak MiB |
|---:|---|---|---|---:|
| 10,000 | 283.359 / 283.106 / 2.093 | 294.784 / 294.357 / 13.190 | 306.040 / 305.762 / 24.399 | 94.0 |
| 105,783 | 3033.409 / 3040.931 / 29.525 | 3178.410 / 3186.480 / 177.261 | 3222.052 / 3228.408 / 219.321 | 136.0 |
| 528,915 | 3142.576 / 3147.639 / 96.170 | 3955.939 / 3955.951 / 903.042 | 4167.380 / 4165.342 / 1113.879 | 336.2 |

### [Host 1](host1.json) · AMD EPYC 9V74 80-Core Processor

| Rows | Find positions | Select rows | FITS job | Peak MiB |
|---:|---|---|---|---:|
| 10,000 | 228.995 / 229.021 / 1.651 | 239.422 / 239.641 / 11.582 | 248.248 / 248.567 / 20.119 | 94.0 |
| 105,783 | 2416.051 / 2410.431 / 25.764 | 2543.136 / 2539.393 / 159.462 | 2566.842 / 2563.190 / 184.184 | 136.0 |
| 528,915 | 2534.183 / 2531.854 / 71.614 | 3260.515 / 3257.047 / 780.619 | 3375.796 / 3373.777 / 897.402 | 336.2 |

### [Host 2](host2.json) · AMD EPYC 7763 64-Core Processor

| Rows | Find positions | Select rows | FITS job | Peak MiB |
|---:|---|---|---|---:|
| 10,000 | 379.494 / 381.972 / 1.923 | 394.301 / 397.006 / 15.740 | 407.274 / 409.963 / 28.612 | 92.7 |
| 105,783 | 4062.827 / 4063.677 / 33.252 | 4251.189 / 4243.518 / 219.198 | 4289.114 / 4279.859 / 256.283 | 134.8 |
| 528,915 | 4108.788 / 4122.735 / 99.224 | 5006.223 / 5012.485 / 987.939 | 5171.343 / 5181.877 / 1153.073 | 335.0 |

### [Host 3](host3.json) · AMD EPYC 9V45 96-Core Processor

| Rows | Find positions | Select rows | FITS job | Peak MiB |
|---:|---|---|---|---:|
| 10,000 | 157.312 / 157.377 / 1.329 | 164.461 / 164.825 / 8.071 | 171.639 / 172.004 / 14.640 | 94.0 |
| 105,783 | 1744.276 / 1743.151 / 21.307 | 1859.295 / 1866.874 / 151.765 | 1878.911 / 1886.254 / 171.719 | 136.0 |
| 528,915 | 1802.166 / 1816.311 / 86.999 | 2464.700 / 2439.404 / 723.136 | 2564.898 / 2543.330 / 826.377 | 336.1 |
