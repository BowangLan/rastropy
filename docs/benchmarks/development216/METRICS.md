# Detailed radius search results

Times are medians in seconds. Brackets show paired 95% bootstrap intervals. A/A is the ratio of two runs of the same Astropy implementation. A check mark means the entire A/A interval is within 5% of unity. The point screen uses unrounded values from the [method](METHOD.md). Rows share data and cannot be counted as independent projects.

## Observed SDSS searches on the initial wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Prepared search | 27.79215 | 0.06685 | 415.75× [354.41, 508.68] | 0.975 [0.889, 1.040] | faster |
| Fresh tree | 30.91179 | 0.15212 | 203.21× [159.64, 249.66] | 1.024 [0.937, 1.103] | faster |
| File through selection with reference cosmology | 30.70547 | 2.48442 | 12.36× [11.75, 12.59] | 1.031 [0.976, 1.070] | faster |

## Observed SDSS with both imports on the corrected wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Read and parse | 0.65944 | 0.73900 | 0.89× [0.80, 2.27] | 0.873 [0.832, 1.967] | inconclusive |
| Compute angular limits | 2.34569 | 0.01730 | 135.61× [91.50, 170.05] | 1.277 [0.830, 1.609] | inconclusive |
| Construct, search and select | 31.65336 | 0.14675 | 215.69× [134.40, 338.31] | 0.998 [0.754, 1.182] | faster |
| From loaded columns | 34.15483 | 0.17360 | 196.75× [131.88, 297.88] | 1.011 [0.779, 1.206] | faster |
| From compressed file | 35.73541 | 0.97195 | 36.77× [33.53, 49.17] | 1.038 [0.801, 1.202] | faster |

## Observed SDSS with both imports on the initial wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Read and parse | 0.73341 | 0.71057 | 1.03× [0.65, 1.08] | 1.190 [0.836, 1.546] | inconclusive |
| Compute angular limits | 1.77112 | 0.01582 | 111.93× [49.87, 260.35] | 0.937 [0.749, 2.010] | inconclusive |
| Construct, search and select | 29.46369 | 0.11309 | 260.53× [204.26, 296.51] | 0.947 [0.736, 1.480] | inconclusive |
| From loaded columns | 31.33456 | 0.12892 | 243.06× [174.09, 293.74] | 0.950 [0.736, 1.505] | inconclusive |
| From compressed file | 32.08804 | 0.83406 | 38.47× [30.63, 52.15] | 0.955 [0.738, 1.505] | faster |

## Generated medium on the initial wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Individual angles | 2.62623 | 0.01333 | 196.98× [154.19, 243.29] | 0.992 [0.795, 1.079] | faster |
| Fixed angle | 0.04432 | 0.01037 | 4.27× [3.71, 4.76] | 0.904 [0.864, 1.099] | inconclusive |
| Physical radii | 0.39471 | 0.01653 | 23.87× [20.96, 28.77] | 1.059 [0.836, 1.168] | inconclusive |

## Generated large on the initial wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Individual angles | 27.23834 | 0.32618 | 83.51× [73.32, 116.91] | 1.014 [0.948, 1.025] | faster |
| Fixed angle | 0.58954 | 0.23442 | 2.51× [1.95, 3.93] | 0.878 [0.718, 1.122] | inconclusive |
| Physical radii | 4.03499 | 0.29632 | 13.62× [7.46, 15.05] | 0.901 [0.748, 1.060] | inconclusive |

## Generated super on the initial wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Individual angles | 71.18199 | 2.44891 | 29.07× [24.74, 36.09] | 0.985 [0.903, 1.086] | faster |
| Fixed angle | 2.99877 | 1.73793 | 1.73× [0.67, 1.84] | 1.040 [0.861, 1.193] | inconclusive |
| Physical radii | 10.89309 | 2.97741 | 3.66× [3.65, 4.01] | 0.993 [0.931, 1.073] | faster |

## Generated medium on the corrected wheel

| Scope | Astropy | Rastropy | Ratio | A/A | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Individual angles | 2.55062 | 0.01143 | 223.22× [200.23, 241.67] | 1.043 [0.970, 1.085] | faster |
| Fixed angle | 0.04503 | 0.01040 | 4.33× [3.95, 4.62] | 1.011 [0.948, 1.066] | faster |
| Physical radii | 0.36252 | 0.01474 | 24.59× [21.31, 26.64] | 1.038 [0.968, 1.109] | faster |

## Peak resident memory by process

MiB including setup in separate workers. No RSS was measured for both imports.

| Scope | Queries | Catalog | Pairs | Astropy | Rastropy |
| --- | ---: | ---: | ---: | ---: | ---: |
| sky_sdss | 105,783 | 105,783 | 112,222 | 179.1 | 171.4 |
| sky_sdss_cold | 105,783 | 105,783 | 112,222 | 178.2 | 172.7 |
| sky_sdss_pipeline | 105,783 | 105,783 | 112,222 | 180.1 | 175.3 |
| medium Individual angles | 10,000 | 100,000 | 4,990 | 155.3 | 154.9 |
| medium Fixed angle | 10,000 | 100,000 | 5,157 | 155.1 | 155.1 |
| medium Physical radii | 10,000 | 100,000 | 5,068 | 153.8 | 156.1 |
| large Individual angles | 100,000 | 1,000,000 | 49,666 | 289.3 | 289.5 |
| large Fixed angle | 100,000 | 1,000,000 | 51,569 | 288.7 | 288.6 |
| large Physical radii | 100,000 | 1,000,000 | 50,636 | 292.5 | 310.9 |
| super Individual angles | 250,000 | 5,000,000 | 124,258 | 773.0 | 841.7 |
| super Fixed angle | 250,000 | 5,000,000 | 128,943 | 771.2 | 782.7 |
| super Physical radii | 250,000 | 5,000,000 | 126,493 | 818.6 | 972.1 |
| confirmation Individual angles | 10,000 | 100,000 | 4,990 | 155.2 | 155.3 |
| confirmation Fixed angle | 10,000 | 100,000 | 5,157 | 155.1 | 155.0 |
| confirmation Physical radii | 10,000 | 100,000 | 5,068 | 153.8 | 155.6 |

## Independent search

Every distinct fixture was checked. Errors are maximum absolute differences against the independent formula. The two library results had identical array bytes.

| Scope | Candidates tested | Pairs | Angle error in degrees | Distance error | Closest tested gap to limit |
| --- | ---: | ---: | ---: | ---: | ---: |
| sky_sdss_pipeline | 13,855,648 | 112,222 | 4.41e-14 | 7.71e-16 chord | 5.74e-08 rad |
| medium Individual angles | 15,212 | 4,990 | 4.54e-14 | 7.92e-16 chord | 3.05e-09 rad |
| medium Fixed angle | 16,761 | 5,157 | 4.54e-14 | 7.92e-16 chord | 2.22e-06 rad |
| medium Physical radii | 12,314 | 5,068 | 4.54e-14 | 8.74e-16 kpc | 1.63e-07 kpc |
| large Individual angles | 1,065,435 | 49,666 | 4.9e-14 | 8.55e-16 chord | 4.43e-10 rad |
| large Fixed angle | 1,210,674 | 51,569 | 4.9e-14 | 8.55e-16 chord | 2.87e-07 rad |
| large Physical radii | 768,195 | 50,636 | 4.9e-14 | 1.06e-15 kpc | 3.9e-08 kpc |
| super Individual angles | 12,792,623 | 124,258 | 4.81e-14 | 8.4e-16 chord | 9.34e-11 rad |
| super Fixed angle | 14,604,144 | 128,943 | 4.81e-14 | 8.4e-16 chord | 1.6e-08 rad |
| super Physical radii | 9,087,423 | 126,493 | 4.81e-14 | 1.17e-15 kpc | 5.24e-09 kpc |
