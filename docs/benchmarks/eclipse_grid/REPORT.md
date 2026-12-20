# Repeated full-grid eclipse searches

[Conclusions](README.md) · [Protocol](METHOD.md) · [Verifier](verify.py)

One unscored warm-up and eight scored rounds per configuration per source. Medians and paired differences are in seconds. Brackets show 95% within-run intervals from resampling complete matched rounds. Each case has its own host. Keep the observational case and synthetic injections separate.

| Search | Clock | Astropy | Repeat | Rastropy | Repeat | Paired ratio | Paired seconds saved | Decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| ZTF J1637+4917 | wall | 172.1261 | 172.1151 | 19.9027 | 20.0124 | 8.66 [8.48, 8.72] | 152.15 [150.35, 153.29] | Faster |
| ZTF J1637+4917 | cpu | 172.1059 | 172.0953 | 19.8992 | 20.0082 | 8.66 [8.48, 8.72] | 152.13 [150.33, 153.27] | Faster |
| Short-period injection | wall | 7.3251 | 7.3310 | 2.1820 | 2.1354 | 3.37 [3.34, 3.38] | 5.15 [5.13, 5.19] | Faster |
| Short-period injection | cpu | 7.3248 | 7.3292 | 2.1819 | 2.1353 | 3.37 [3.34, 3.38] | 5.15 [5.13, 5.19] | Faster |
| Long-period injection | wall | 216.9611 | 217.6760 | 31.0635 | 30.7433 | 7.02 [6.94, 7.07] | 185.99 [185.61, 188.87] | Faster |
| Long-period injection | cpu | 216.9225 | 217.6382 | 31.0564 | 30.7379 | 7.02 [6.94, 7.07] | 185.96 [185.58, 188.84] | Faster |

Both repeat intervals must stay within 0.95–1.05 for each speed comparison. RSS is the maximum observed process peak across the eight scored visits, including input arrays and setup.

| Search | Clock | Astropy ÷ repeat | Rastropy ÷ repeat |
|---|---|---:|---:|
| ZTF J1637+4917 | wall | 0.9981 [0.9813, 1.0100] | 0.9945 [0.9865, 1.0033] |
| ZTF J1637+4917 | cpu | 0.9981 [0.9813, 1.0100] | 0.9945 [0.9867, 1.0031] |
| Short-period injection | wall | 0.9998 [0.9989, 1.0026] | 1.0264 [1.0109, 1.0327] |
| Short-period injection | cpu | 0.9998 [0.9993, 1.0026] | 1.0264 [1.0109, 1.0306] |
| Long-period injection | wall | 0.9986 [0.9918, 1.0134] | 1.0116 [0.9988, 1.0215] |
| Long-period injection | cpu | 0.9986 [0.9918, 1.0134] | 1.0116 [0.9988, 1.0213] |

| Search | Astropy MiB | Repeat | Rastropy MiB | Repeat |
|---|---:|---:|---:|---:|
| ZTF J1637+4917 | 526.89 | 526.84 | 588.33 | 588.41 |
| Short-period injection | 155.15 | 155.14 | 175.34 | 175.37 |
| Long-period injection | 530.95 | 530.85 | 591.70 | 591.67 |

## ZTF J1637+4917

[Raw matched visits](j1637.json) · [Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50654135566/job/156302087042) · AMD EPYC 9V45 96-Core Processor

837 observations spanning 363.109272 days. 6,535,967 trial periods and 13 durations. Reference period 0.04270769 days. Frequency step 1.3769959581e-05 per day. The first maximum missed the one-step recovery test. The winning mask contains 15 observations. All 36 visits returned identical fitted arrays, ties and masks. All nine array and mask fingerprints also match the exploratory run.

| Zero-based index | Days | Error in frequency steps | Same mask as first |
|---:|---:|---:|---|
| 974,220 | 0.042707720701674 | 1.222410 | yes |
| 974,221 | 0.042707695585979 | 0.222410 | yes |

| Round | Order | Astropy (s) | Repeat | Rastropy (s) | Repeat |
|---|---|---:|---:|---:|---:|
| Warm-up | stock → control → rust → repeat | 167.482219 | 171.625666 | 20.016906 | 19.864518 |
| 1 | stock → rust → control → repeat | 172.339725 | 170.535098 | 19.757690 | 19.927287 |
| 2 | rust → repeat → stock → control | 170.089681 | 172.177829 | 19.746951 | 19.960248 |
| 3 | control → stock → repeat → rust | 171.912386 | 171.932684 | 19.741865 | 20.012486 |
| 4 | repeat → control → rust → stock | 170.566802 | 171.209890 | 20.219029 | 20.152433 |
| 5 | rust → stock → repeat → control | 173.779056 | 172.052461 | 20.489624 | 19.760977 |
| 6 | stock → control → rust → repeat | 172.441917 | 182.086492 | 20.318730 | 20.368447 |
| 7 | control → repeat → stock → rust | 171.344526 | 174.611511 | 19.536208 | 20.167925 |
| 8 | repeat → rust → control → stock | 174.412002 | 172.911918 | 20.047741 | 20.012227 |

## Short-period injection

[Raw matched visits](short.json) · [Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50654135566/job/156302087177) · INTEL(R) XEON(R) PLATINUM 8573C

300 observations spanning 365.000000 days. 1,095,001 trial periods and 8 durations. Reference period 0.00617000 days. Frequency step 0.00013698630137 per day. The first maximum passed the one-step recovery test. The winning mask contains 41 observations. All 36 visits returned identical fitted arrays, ties and masks. All nine array and mask fingerprints also match the exploratory run.

| Zero-based index | Days | Error in frequency steps | Same mask as first |
|---:|---:|---:|---|
| 453,144 | 0.006170001284713 | 0.246353 | yes |

| Round | Order | Astropy (s) | Repeat | Rastropy (s) | Repeat |
|---|---|---:|---:|---:|---:|
| Warm-up | stock → control → rust → repeat | 7.606033 | 7.407842 | 2.397371 | 2.285825 |
| 1 | stock → rust → control → repeat | 7.374835 | 7.355870 | 2.182438 | 2.146054 |
| 2 | rust → repeat → stock → control | 7.324540 | 7.317211 | 2.190097 | 2.125180 |
| 3 | control → stock → repeat → rust | 7.323936 | 7.332227 | 2.378553 | 2.225167 |
| 4 | repeat → control → rust → stock | 7.321617 | 7.492540 | 2.169013 | 2.145573 |
| 5 | rust → stock → repeat → control | 7.389266 | 7.334234 | 2.181491 | 2.118669 |
| 6 | stock → control → rust → repeat | 7.325633 | 7.329319 | 2.168855 | 2.119963 |
| 7 | control → repeat → stock → rust | 7.330612 | 7.329775 | 2.190480 | 2.121212 |
| 8 | repeat → rust → control → stock | 7.323912 | 7.328256 | 2.178182 | 2.199606 |

## Long-period injection

[Raw matched visits](long.json) · [Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50654135566/job/156302087189) · AMD EPYC 7763 64-Core Processor

300 observations spanning 365.000000 days. 6,570,001 trial periods and 13 durations. Reference period 0.03457000 days. Frequency step 1.3698630137e-05 per day. The first maximum passed the one-step recovery test. The winning mask contains 6 observations. All 36 visits returned identical fitted arrays, ties and masks. All nine array and mask fingerprints also match the exploratory run.

| Zero-based index | Days | Error in frequency steps | Same mask as first |
|---:|---:|---:|---|
| 1,381,658 | 0.034569991921040 | 0.493491 | yes |

| Round | Order | Astropy (s) | Repeat | Rastropy (s) | Repeat |
|---|---|---:|---:|---:|---:|
| Warm-up | stock → control → rust → repeat | 216.932701 | 217.226087 | 30.813898 | 30.633002 |
| 1 | stock → rust → control → repeat | 220.048817 | 217.141689 | 31.174033 | 30.769238 |
| 2 | rust → repeat → stock → control | 216.577231 | 216.670664 | 31.191742 | 30.579347 |
| 3 | control → stock → repeat → rust | 216.959543 | 218.755768 | 31.275998 | 30.617940 |
| 4 | repeat → control → rust → stock | 218.909171 | 216.914743 | 30.885725 | 30.575994 |
| 5 | rust → stock → repeat → control | 216.845827 | 218.210392 | 30.880817 | 30.918494 |
| 6 | stock → control → rust → repeat | 223.897561 | 219.415228 | 31.674253 | 30.841640 |
| 7 | control → repeat → stock → rust | 216.962649 | 219.330470 | 30.952947 | 31.380733 |
| 8 | repeat → rust → control → stock | 216.554689 | 217.049621 | 30.941949 | 30.717333 |
