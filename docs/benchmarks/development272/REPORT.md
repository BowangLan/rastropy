# Kepler-69 and ZTF transit searches

Wall times are medians in seconds. The last timing column gives the paired
95% bootstrap interval for the ratio. The three notebook clocks overlap.
Memory is peak RSS in MiB from a separate run of the second arm.

| Case | Baseline | Arm | Baseline s | Arm s | Ratio | 95% interval | MiB | Status |
|---|---|---|---:|---:|---:|---:|---:|---|
| Notebook | reference | control | 97.93874 | 92.44590 | 1.059 | 0.967–1.100 | — | unstable |
| Notebook | reference | candidate | 97.93874 | 62.35563 | 1.571 | 1.415–1.654 | — | inconclusive |
| All cells | reference | control | 69.67740 | 64.11699 | 1.087 | 0.979–1.107 | — | unstable |
| All cells | reference | candidate | 69.67740 | 34.27850 | 2.033 | 1.716–2.281 | — | inconclusive |
| Search cells | reference | control | 41.83429 | 39.11530 | 1.070 | 0.965–1.155 | — | unstable |
| Search cells | reference | candidate | 41.83429 | 8.43811 | 4.958 | 3.830–5.690 | — | inconclusive |
| medium | stock | control | 0.90393 | 0.75077 | 1.204 | 0.874–1.411 | 59.4 | unstable |
| medium | stock | previous | 0.90393 | 0.25983 | 3.479 | 1.809–4.243 | 63.0 | inconclusive |
| medium | stock | current | 0.90393 | 0.01766 | 51.185 | 25.007–59.211 | 62.9 | inconclusive |
| medium | previous | current | 0.25983 | 0.01766 | 14.713 | 8.258–27.311 | 62.9 | inconclusive |
| large | stock | control | 7.69003 | 8.05555 | 0.955 | 0.895–1.055 | 60.3 | unstable |
| large | stock | previous | 7.69003 | 2.20282 | 3.491 | 3.039–3.867 | 63.1 | inconclusive |
| large | stock | current | 7.69003 | 0.30281 | 25.396 | 24.012–29.122 | 62.9 | inconclusive |
| large | previous | current | 2.20282 | 0.30281 | 7.275 | 6.604–8.800 | 62.9 | inconclusive |
| super | stock | control | 28.56180 | 27.60603 | 1.035 | 0.942–1.116 | 63.7 | unstable |
| super | stock | previous | 28.56180 | 9.01192 | 3.169 | 2.729–3.607 | 66.2 | inconclusive |
| super | stock | current | 28.56180 | 0.96059 | 29.733 | 26.976–31.875 | 66.1 | inconclusive |
| super | previous | current | 9.01192 | 0.96059 | 9.382 | 8.474–10.372 | 66.1 | inconclusive |

## What if both search cells took zero time?

For each timed stock process, divide its elapsed time by the time left
after removing both search cells, including their plots. The median of
the ten ratios is 1.74×. Restricting the same calculation to the
17 cells gives 2.53×. These estimates assume all other costs stay fixed.

## Survey grid

| Tier | Objects | Visits | Period trials | Sparse periods | Reference windows |
|---|---:|---:|---:|---:|---:|
| medium | 1 | 77 | 2,048 | 2,048 | 161,684,475 |
| large | 8 | 1,253 | 16,384 | 15,001 | 1,293,475,800 |
| super | 32 | 4,144 | 65,536 | 61,930 | 5,173,903,200 |

## Separate per-star experiment

Each of 32 stars received three calls per arm in one warm process.
Intervals resample stars and describe this sample only.

* Median stock/control ratio of 1.006× with 95% interval 0.913–1.056×.
* Median stock/Rastropy ratio of 35.494× with 95% interval 27.769–46.394× (inconclusive).
* 0 of 32 point estimates reached 100×.
