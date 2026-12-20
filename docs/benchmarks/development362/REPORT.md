# Legacy Surveys DR9 · photometry and redshifts

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/be4bc8323899e2240e698fffe0a7a51108a1f3e2) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50581841919)

The same `astropy.table.hstack` call runs in both versions. Rastropy enables
`accelerate_hstack()` for the job. Each job includes one stack. Its time
is already in the FITS job row. The two column choices produce identical
output files for a given size.

Times are wall medians in ms. Ratios are medians of paired wall times
with 95% bootstrap intervals. The repeat column is a second Astropy process.
An unstable stock repeat withholds the speedup. The projection comparison
changes the code in stock Astropy and receives no Rust credit.

## 16,384 objects → 2,210 saved to FITS

[30 rounds](medium.json) · AMD EPYC 9V74 80-Core Processor · one logical CPU

| Columns | Clock | Astropy | Repeat | Rastropy | Stock/repeat | Speedup | Result |
|---:|---|---:|---:|---:|---|---|---|
| 129 | hstack | 11.031 | 11.004 | 4.365 | 1.001× [0.996, 1.008] | 2.530× [2.507, 2.542] | Faster |
| 129 | FITS job | 53.793 | 53.702 | 47.151 | 1.003× [1.000, 1.007] | 1.142× [1.138, 1.144] | Faster |
| 19 | hstack | 1.121 | 1.123 | 0.791 | 0.994× [0.985, 1.002] | 1.420× [1.400, 1.435] | Faster |
| 19 | FITS job | 44.020 | 43.956 | 43.544 | 1.003× [0.998, 1.004] | 1.012× [1.008, 1.014] | Inconclusive |

Stock FITS job with 129 vs. 19 columns, **1.222× [1.219, 1.228]** (faster).

| Peak process RSS (MiB) | Astropy | Repeat | Rastropy |
|---|---:|---:|---:|
| 129 columns | 89.7 | 89.8 | 95.2 |
| 19 columns | 83.9 | 83.5 | 88.9 |

## 131,072 objects → 17,231 saved to FITS

[24 rounds](large.json) · AMD EPYC 9V74 80-Core Processor · one logical CPU

| Columns | Clock | Astropy | Repeat | Rastropy | Stock/repeat | Speedup | Result |
|---:|---|---:|---:|---:|---|---|---|
| 129 | hstack | 72.197 | 71.986 | 47.282 | 0.999× [0.995, 1.006] | 1.527× [1.519, 1.532] | Faster |
| 129 | FITS job | 128.596 | 128.367 | 103.843 | 0.998× [0.993, 1.003] | 1.239× [1.235, 1.245] | Faster |
| 19 | hstack | 9.272 | 9.037 | 7.543 | 1.018× [1.014, 1.024] | 1.256× [1.230, 1.268] | Faster |
| 19 | FITS job | 66.126 | 65.699 | 63.829 | 1.004× [0.997, 1.011] | 1.037× [1.033, 1.043] | Inconclusive |

Stock FITS job with 129 vs. 19 columns, **1.946× [1.928, 1.957]** (faster).

| Peak process RSS (MiB) | Astropy | Repeat | Rastropy |
|---|---:|---:|---:|
| 129 columns | 204.9 | 205.2 | 210.2 |
| 19 columns | 150.8 | 150.7 | 157.1 |

## 2,014,996 objects → 264,833 saved to FITS

[18 rounds](super.json) · AMD EPYC 7763 64-Core Processor · one logical CPU

| Columns | Clock | Astropy | Repeat | Rastropy | Stock/repeat | Speedup | Result |
|---:|---|---:|---:|---:|---|---|---|
| 129 | hstack | 1,551.755 | 1,521.130 | 520.814 | 1.025× [1.003, 1.039] | 2.993× [2.904, 3.029] | Faster |
| 129 | FITS job | 1,897.050 | 1,865.341 | 867.001 | 1.020× [1.004, 1.032] | 2.193× [2.149, 2.238] | Faster |
| 19 | hstack | 182.655 | 182.899 | 90.404 | 1.008× [0.993, 1.036] | 2.054× [1.999, 2.089] | Faster |
| 19 | FITS job | 532.115 | 534.341 | 439.529 | 1.000× [0.986, 1.014] | 1.218× [1.204, 1.235] | Faster |

Stock FITS job with 129 vs. 19 columns, **3.552× [3.515, 3.612]** (faster).

| Peak process RSS (MiB) | Astropy | Repeat | Rastropy |
|---|---:|---:|---:|
| 129 columns | 2,088.2 | 2,088.2 | 2,093.5 |
| 19 columns | 1,251.9 | 1,251.9 | 1,257.0 |

The RSS values include setup, previous visits and validation in each
persistent interpreter. Each size ran on its own worker, with a warm
filesystem. Intervals describe variation within a worker. They do not
estimate variation across computers, sky regions or software versions.
