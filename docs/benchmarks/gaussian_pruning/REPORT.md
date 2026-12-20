# Comparing Gaussian Bayesian Blocks on ten workloads

[Main results](README.md) · [Design](METHOD.md) · [Solver argument](PROOF.md) · [Measurements](https://github.com/BowangLan/rastropy/actions/runs/50675928400) · [Score counts](work.json)

Each row is one complete workload on one logical CPU. Every visit with all six workers must produce the same scientific record and file bytes. Timing starts at local input or simulation and ends at saved ECSV. Fitting includes the public function, dispatch, prior, every fit and the Python loop.

Warmups are excluded from times. Each of twelve rows of the balanced schedule contains a batch for each worker. Divide by its batch size before reporting seconds. Take ratios within rounds before the median. Saved seconds are also paired medians. Brackets contain the 2.5th and 97.5th percentiles of 10,000 resamples of complete rounds.

Each control divides an implementation's primary time by its repeat. A ratio is withheld if either control interval extends outside 0.95–1.05. Raw values stay visible. Faster requires a median above 1.05 and a lower bound above one. The ≥100× label also requires that lower bound to reach 100. Slower requires a median below 0.95 and an upper bound below one. Other results are inconclusive. Different clocks have separate decisions.

[CPU](#complete-job-cpu) · [Elapsed](#complete-job-elapsed) · [Fit CPU](#fitting-only-cpu) · [Fit elapsed](#fitting-only-elapsed) · [Memory](#peak-memory) · [Candidate scores](#candidate-scores)

## Complete job, CPU

Median seconds per job, including every curve in the named set. Each implementation has an independent repeat in the next column.

| Case | Astropy | Repeat | Earlier Rust | Repeat | Rastropy | Repeat |
|---|---:|---:|---:|---:|---:|---:|
| [Kepler-69 · low scatter](low.json) | 0.2637282 | 0.2641159 | 0.0083605 | 0.0083184 | 0.0072957 | 0.0072800 |
| [GJ 1243 · long cadence](flare.json) | 0.2435683 | 0.2407465 | 0.0160290 | 0.0159669 | 0.0157859 | 0.0159180 |
| [KIC 9832227 · binary](binary.json) | 0.2840910 | 0.2877388 | 0.0187989 | 0.0188160 | 0.0189047 | 0.0188399 |
| [KIC 9650712 · active galaxy](agn.json) | 0.2648767 | 0.2652872 | 0.0073384 | 0.0072717 | 0.0072326 | 0.0073131 |
| [GJ 1243 flare search](gj1243.json) | 30.4628749 | 30.3857818 | 0.1388740 | 0.1375538 | 0.1375848 | 0.1387245 |
| [Noise only · 10 × 5,000 points](noise.json) | 2.5288616 | 2.5267526 | 0.2627155 | 0.2629419 | 0.0111845 | 0.0111022 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 2.5287477 | 2.5401420 | 0.1241761 | 0.1234562 | 0.0108853 | 0.0109025 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 2.5178286 | 2.5306526 | 0.0078324 | 0.0078078 | 0.0077650 | 0.0077163 |
| [Noise only · 1 × 50,000 points](quiet50.json) | 13.2024731 | 13.1090615 | 2.0368431 | 2.0400009 | 0.0135151 | 0.0135091 |
| [One faint interval · 1 × 50,000 points](dip50.json) | 13.1394820 | 13.1425617 | 1.0169706 | 1.0158764 | 0.0136425 | 0.0135290 |

### Astropy time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 36.160 [35.492, 36.300] | 0.2563037 | 0.9975 [0.9935, 1.0007] | 1.0042 [0.9985, 1.0147] | Faster |
| [GJ 1243 · long cadence](flare.json) | 15.382 [15.302, 15.457] | 0.2277454 | 1.0116 [1.0086, 1.0131] | 0.9991 [0.9839, 1.0019] | Faster |
| [KIC 9832227 · binary](binary.json) | 15.049 [14.872, 15.105] | 0.2652369 | 0.9879 [0.9871, 0.9922] | 1.0050 [0.9990, 1.0119] | Faster |
| [KIC 9650712 · active galaxy](agn.json) | 36.598 [36.356, 36.847] | 0.2576702 | 0.9990 [0.9941, 1.0009] | 0.9902 [0.9828, 0.9958] | Faster |
| [GJ 1243 flare search](gj1243.json) | 223.030 [219.839, 226.869] | 30.3261101 | 1.0024 [0.9954, 1.0089] | 0.9805 [0.9584, 1.0184] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 227.161 [225.547, 228.750] | 2.5177940 | 1.0021 [0.9978, 1.0099] | 1.0053 [0.9846, 1.0163] | ≥100× |
| [One bright interval · 10 × 5,000 points](excursion.json) | 233.658 [229.559, 235.350] | 2.5180343 | 0.9963 [0.9877, 1.0027] | 0.9906 [0.9860, 1.0057] | ≥100× |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 325.311 [318.578, 330.419] | 2.5100971 | 0.9966 [0.9942, 0.9996] | 0.9953 [0.9809, 1.0216] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 979.130 [976.231, 981.488] | 13.1889503 | 1.0070 [1.0053, 1.0102] | 0.9990 [0.9960, 1.0059] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 971.605 [954.215, 976.207] | 13.1260223 | 1.0005 [0.9994, 1.0030] | 1.0123 [0.9941, 1.0228] | ≥100× |

### Earlier Rust time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 1.142 [1.133, 1.150] | 0.0010565 | 0.9994 [0.9920, 1.0103] | 1.0042 [0.9985, 1.0147] | Faster |
| [GJ 1243 · long cadence](flare.json) | 1.016 [1.006, 1.020] | 0.0002555 | 1.0049 [0.9987, 1.0142] | 0.9991 [0.9839, 1.0019] | Inconclusive |
| [KIC 9832227 · binary](binary.json) | 0.993 [0.985, 0.998] | -0.0001247 | 0.9974 [0.9908, 1.0068] | 1.0050 [0.9990, 1.0119] | Inconclusive |
| [KIC 9650712 · active galaxy](agn.json) | 1.013 [1.007, 1.023] | 0.0000913 | 1.0102 [0.9969, 1.0221] | 0.9902 [0.9828, 0.9958] | Inconclusive |
| [GJ 1243 flare search](gj1243.json) | 1.018 [0.985, 1.040] | 0.0024404 | 1.0032 [0.9928, 1.0132] | 0.9805 [0.9584, 1.0184] | Inconclusive |
| [Noise only · 10 × 5,000 points](noise.json) | 23.479 [23.277, 23.643] | 0.2516056 | 0.9960 [0.9855, 1.0010] | 1.0053 [0.9846, 1.0163] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 11.409 [11.246, 11.763] | 0.1133968 | 1.0168 [1.0006, 1.0393] | 0.9906 [0.9860, 1.0057] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 1.004 [0.985, 1.023] | 0.0000308 | 1.0020 [0.9783, 1.0157] | 0.9953 [0.9809, 1.0216] | Inconclusive |
| [Noise only · 1 × 50,000 points](quiet50.json) | 150.667 [150.513, 151.926] | 2.0233469 | 0.9985 [0.9947, 1.0034] | 0.9990 [0.9960, 1.0059] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 74.535 [73.887, 75.465] | 1.0033728 | 1.0013 [1.0004, 1.0026] | 1.0123 [0.9941, 1.0228] | Faster |

### Astropy time divided by Earlier Rust time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 31.574 [31.413, 31.804] | 0.2552700 | 0.9975 [0.9935, 1.0007] | 0.9994 [0.9920, 1.0103] | Faster |
| [GJ 1243 · long cadence](flare.json) | 15.180 [15.147, 15.229] | 0.2275669 | 1.0116 [1.0086, 1.0131] | 1.0049 [0.9987, 1.0142] | Faster |
| [KIC 9832227 · binary](binary.json) | 15.145 [15.030, 15.171] | 0.2653292 | 0.9879 [0.9871, 0.9922] | 0.9974 [0.9908, 1.0068] | Faster |
| [KIC 9650712 · active galaxy](agn.json) | 36.100 [35.435, 36.358] | 0.2575563 | 0.9990 [0.9941, 1.0009] | 1.0102 [0.9969, 1.0221] | Faster |
| [GJ 1243 flare search](gj1243.json) | 220.901 [217.064, 223.666] | 30.3245586 | 1.0024 [0.9954, 1.0089] | 1.0032 [0.9928, 1.0132] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 9.650 [9.614, 9.753] | 2.2640106 | 1.0021 [0.9978, 1.0099] | 0.9960 [0.9855, 1.0010] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 20.313 [19.655, 20.548] | 2.4037114 | 0.9963 [0.9877, 1.0027] | 1.0168 [1.0006, 1.0393] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 321.800 [318.014, 331.230] | 2.5100935 | 0.9966 [0.9942, 0.9996] | 1.0020 [0.9783, 1.0157] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 6.484 [6.452, 6.491] | 11.1619175 | 1.0070 [1.0053, 1.0102] | 0.9985 [0.9947, 1.0034] | Faster |
| [One faint interval · 1 × 50,000 points](dip50.json) | 12.931 [12.887, 13.029] | 12.1237391 | 1.0005 [0.9994, 1.0030] | 1.0013 [1.0004, 1.0026] | Faster |

## Complete job, elapsed

Median seconds per job, including every curve in the named set. Each implementation has an independent repeat in the next column.

| Case | Astropy | Repeat | Earlier Rust | Repeat | Rastropy | Repeat |
|---|---:|---:|---:|---:|---:|---:|
| [Kepler-69 · low scatter](low.json) | 0.2637448 | 0.2641313 | 0.0083578 | 0.0083166 | 0.0072940 | 0.0072788 |
| [GJ 1243 · long cadence](flare.json) | 0.2435850 | 0.2407621 | 0.0160270 | 0.0159646 | 0.0157839 | 0.0159167 |
| [KIC 9832227 · binary](binary.json) | 0.2841296 | 0.2877566 | 0.0187978 | 0.0188145 | 0.0189029 | 0.0188390 |
| [KIC 9650712 · active galaxy](agn.json) | 0.2648926 | 0.2653030 | 0.0073369 | 0.0072698 | 0.0072301 | 0.0073107 |
| [GJ 1243 flare search](gj1243.json) | 30.4705648 | 30.3899055 | 0.1388714 | 0.1375621 | 0.1376073 | 0.1387325 |
| [Noise only · 10 × 5,000 points](noise.json) | 2.5292272 | 2.5278112 | 0.2627882 | 0.2629727 | 0.0111831 | 0.0111094 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 2.5290915 | 2.5404534 | 0.1241863 | 0.1234714 | 0.0108892 | 0.0108991 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 2.5181565 | 2.5309721 | 0.0078294 | 0.0078107 | 0.0077617 | 0.0077133 |
| [Noise only · 1 × 50,000 points](quiet50.json) | 13.2039844 | 13.1105165 | 2.0370510 | 2.0402309 | 0.0135126 | 0.0135067 |
| [One faint interval · 1 × 50,000 points](dip50.json) | 13.1411423 | 13.1442658 | 1.0170971 | 1.0159755 | 0.0136398 | 0.0135267 |

### Astropy time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 36.169 [35.507, 36.313] | 0.2563207 | 0.9975 [0.9935, 1.0007] | 1.0043 [0.9985, 1.0146] | Faster |
| [GJ 1243 · long cadence](flare.json) | 15.385 [15.305, 15.459] | 0.2277595 | 1.0116 [1.0086, 1.0131] | 0.9991 [0.9840, 1.0018] | Faster |
| [KIC 9832227 · binary](binary.json) | 15.042 [14.874, 15.107] | 0.2652590 | 0.9880 [0.9871, 0.9922] | 1.0051 [0.9989, 1.0119] | Faster |
| [KIC 9650712 · active galaxy](agn.json) | 36.612 [36.364, 36.862] | 0.2576885 | 0.9990 [0.9941, 1.0009] | 0.9902 [0.9828, 0.9959] | Faster |
| [GJ 1243 flare search](gj1243.json) | 223.065 [219.860, 226.880] | 30.3339030 | 1.0024 [0.9954, 1.0089] | 0.9806 [0.9584, 1.0184] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 227.250 [225.522, 228.809] | 2.5181622 | 1.0021 [0.9975, 1.0099] | 1.0053 [0.9847, 1.0164] | ≥100× |
| [One bright interval · 10 × 5,000 points](excursion.json) | 233.762 [229.649, 235.508] | 2.5183807 | 0.9963 [0.9878, 1.0031] | 0.9905 [0.9865, 1.0058] | ≥100× |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 325.489 [318.743, 330.586] | 2.5104282 | 0.9965 [0.9942, 0.9999] | 0.9953 [0.9810, 1.0218] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 979.686 [976.503, 981.754] | 13.1904642 | 1.0072 [1.0053, 1.0102] | 0.9990 [0.9960, 1.0059] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 972.174 [954.533, 976.481] | 13.1276847 | 1.0007 [0.9994, 1.0030] | 1.0122 [0.9942, 1.0228] | ≥100× |

### Earlier Rust time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 1.142 [1.133, 1.150] | 0.0010546 | 0.9994 [0.9921, 1.0104] | 1.0043 [0.9985, 1.0146] | Faster |
| [GJ 1243 · long cadence](flare.json) | 1.016 [1.006, 1.020] | 0.0002549 | 1.0049 [0.9988, 1.0143] | 0.9991 [0.9840, 1.0018] | Inconclusive |
| [KIC 9832227 · binary](binary.json) | 0.993 [0.985, 0.998] | -0.0001231 | 0.9975 [0.9908, 1.0067] | 1.0051 [0.9989, 1.0119] | Inconclusive |
| [KIC 9650712 · active galaxy](agn.json) | 1.013 [1.007, 1.023] | 0.0000917 | 1.0103 [0.9969, 1.0220] | 0.9902 [0.9828, 0.9959] | Inconclusive |
| [GJ 1243 flare search](gj1243.json) | 1.018 [0.985, 1.040] | 0.0024518 | 1.0032 [0.9927, 1.0130] | 0.9806 [0.9584, 1.0184] | Inconclusive |
| [Noise only · 10 × 5,000 points](noise.json) | 23.480 [23.281, 23.661] | 0.2516441 | 0.9960 [0.9854, 1.0017] | 1.0053 [0.9847, 1.0164] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 11.406 [11.250, 11.763] | 0.1134069 | 1.0168 [1.0004, 1.0393] | 0.9905 [0.9865, 1.0058] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 1.004 [0.985, 1.022] | 0.0000308 | 1.0020 [0.9787, 1.0157] | 0.9953 [0.9810, 1.0218] | Inconclusive |
| [Noise only · 1 × 50,000 points](quiet50.json) | 150.713 [150.556, 152.038] | 2.0235571 | 0.9984 [0.9947, 1.0034] | 0.9990 [0.9960, 1.0059] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 74.558 [73.910, 75.486] | 1.0034913 | 1.0014 [1.0003, 1.0027] | 1.0122 [0.9942, 1.0228] | Faster |

### Astropy time divided by Earlier Rust time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 31.583 [31.423, 31.813] | 0.2552866 | 0.9975 [0.9935, 1.0007] | 0.9994 [0.9921, 1.0104] | Faster |
| [GJ 1243 · long cadence](flare.json) | 15.183 [15.150, 15.231] | 0.2275828 | 1.0116 [1.0086, 1.0131] | 1.0049 [0.9988, 1.0143] | Faster |
| [KIC 9832227 · binary](binary.json) | 15.147 [15.035, 15.173] | 0.2653484 | 0.9880 [0.9871, 0.9922] | 0.9975 [0.9908, 1.0067] | Faster |
| [KIC 9650712 · active galaxy](agn.json) | 36.110 [35.449, 36.373] | 0.2575731 | 0.9990 [0.9941, 1.0009] | 1.0103 [0.9969, 1.0220] | Faster |
| [GJ 1243 flare search](gj1243.json) | 220.937 [217.110, 223.706] | 30.3322460 | 1.0024 [0.9954, 1.0089] | 1.0032 [0.9927, 1.0130] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 9.636 [9.614, 9.750] | 2.2643148 | 1.0021 [0.9975, 1.0099] | 0.9960 [0.9854, 1.0017] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 20.321 [19.656, 20.546] | 2.4040411 | 0.9963 [0.9878, 1.0031] | 1.0168 [1.0004, 1.0393] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 321.964 [318.181, 331.318] | 2.5104243 | 0.9965 [0.9942, 0.9999] | 1.0020 [0.9787, 1.0157] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 6.484 [6.452, 6.492] | 11.1631856 | 1.0072 [1.0053, 1.0102] | 0.9984 [0.9947, 1.0034] | Faster |
| [One faint interval · 1 × 50,000 points](dip50.json) | 12.931 [12.889, 13.030] | 12.1252766 | 1.0007 [0.9994, 1.0030] | 1.0014 [1.0003, 1.0027] | Faster |

## Fitting only, CPU

Median seconds per job, including every curve in the named set. Each implementation has an independent repeat in the next column.

| Case | Astropy | Repeat | Earlier Rust | Repeat | Rastropy | Repeat |
|---|---:|---:|---:|---:|---:|---:|
| [Kepler-69 · low scatter](low.json) | 0.2571086 | 0.2575020 | 0.0020341 | 0.0020344 | 0.0010686 | 0.0010686 |
| [GJ 1243 · long cadence](flare.json) | 0.2272636 | 0.2244555 | 0.0002794 | 0.0002798 | 0.0002702 | 0.0002804 |
| [KIC 9832227 · binary](binary.json) | 0.2647257 | 0.2682420 | 0.0002720 | 0.0002721 | 0.0002722 | 0.0002718 |
| [KIC 9650712 · active galaxy](agn.json) | 0.2576227 | 0.2580001 | 0.0004668 | 0.0004720 | 0.0004664 | 0.0004667 |
| [GJ 1243 flare search](gj1243.json) | 30.3646991 | 30.2826504 | 0.0369395 | 0.0369220 | 0.0368318 | 0.0366235 |
| [Noise only · 10 × 5,000 points](noise.json) | 2.5267897 | 2.5246574 | 0.2606895 | 0.2609053 | 0.0092614 | 0.0092070 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 2.5263552 | 2.5379869 | 0.1221388 | 0.1213611 | 0.0088513 | 0.0088529 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 2.5140017 | 2.5265748 | 0.0040799 | 0.0040842 | 0.0040756 | 0.0040635 |
| [Noise only · 1 × 50,000 points](quiet50.json) | 13.1996837 | 13.1062906 | 2.0339717 | 2.0371447 | 0.0108326 | 0.0108372 |
| [One faint interval · 1 × 50,000 points](dip50.json) | 13.1365724 | 13.1396478 | 1.0140438 | 1.0129981 | 0.0107646 | 0.0106559 |

### Astropy time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 240.620 [238.660, 240.999] | 0.2560310 | 0.9972 [0.9934, 1.0009] | 1.0007 [0.9977, 1.0055] | ≥100× |
| [GJ 1243 · long cadence](flare.json) | 840.097 [811.786, 852.911] | 0.2269956 | 1.0125 [1.0097, 1.0139] | 0.9594 [0.9541, 1.0001] | ≥100× |
| [KIC 9832227 · binary](binary.json) | 971.718 [944.143, 985.043] | 0.2644542 | 0.9869 [0.9859, 0.9909] | 1.0090 [0.9905, 1.0265] | ≥100× |
| [KIC 9650712 · active galaxy](agn.json) | 552.333 [549.778, 557.315] | 0.2571563 | 0.9991 [0.9940, 1.0011] | 0.9990 [0.9825, 1.0077] | ≥100× |
| [GJ 1243 flare search](gj1243.json) | 826.586 [816.297, 835.047] | 30.3273173 | 1.0026 [0.9958, 1.0090] | 1.0016 [0.9615, 1.0205] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 273.753 [272.706, 275.664] | 2.5175680 | 1.0021 [0.9978, 1.0098] | 1.0074 [0.9895, 1.0093] | ≥100× |
| [One bright interval · 10 × 5,000 points](excursion.json) | 285.070 [282.368, 287.717] | 2.5175925 | 0.9963 [0.9878, 1.0027] | 0.9975 [0.9895, 1.0070] | ≥100× |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 618.849 [611.864, 626.772] | 2.5099552 | 0.9967 [0.9943, 0.9996] | 0.9925 [0.9759, 1.0142] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 1,218.806 [1,215.994, 1,220.628] | 13.1888528 | 1.0070 [1.0053, 1.0102] | 0.9993 [0.9984, 1.0012] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 1,231.386 [1,215.068, 1,232.850] | 13.1259099 | 1.0005 [0.9994, 1.0030] | 1.0099 [1.0016, 1.0169] | ≥100× |

### Earlier Rust time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 1.898 [1.895, 1.907] | 0.0009627 | 0.9994 [0.9951, 1.0037] | 1.0007 [0.9977, 1.0055] | Faster |
| [GJ 1243 · long cadence](flare.json) | 1.031 [1.003, 1.043] | 0.0000084 | 0.9945 [0.9820, 1.0078] | 0.9594 [0.9541, 1.0001] | Inconclusive |
| [KIC 9832227 · binary](binary.json) | 0.993 [0.982, 1.011] | -0.0000021 | 1.0013 [0.9695, 1.0248] | 1.0090 [0.9905, 1.0265] | Inconclusive |
| [KIC 9650712 · active galaxy](agn.json) | 1.003 [0.992, 1.016] | 0.0000012 | 0.9891 [0.9784, 1.0054] | 0.9990 [0.9825, 1.0077] | Inconclusive |
| [GJ 1243 flare search](gj1243.json) | 1.008 [0.981, 1.030] | 0.0002833 | 1.0025 [0.9897, 1.0156] | 1.0016 [0.9615, 1.0205] | Inconclusive |
| [Noise only · 10 × 5,000 points](noise.json) | 28.260 [28.171, 28.359] | 0.2514870 | 0.9961 [0.9853, 1.0010] | 1.0074 [0.9895, 1.0093] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 13.742 [13.659, 13.895] | 0.1132952 | 1.0158 [1.0006, 1.0349] | 0.9975 [0.9895, 1.0070] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 1.003 [0.991, 1.020] | 0.0000106 | 1.0019 [0.9857, 1.0130] | 0.9925 [0.9759, 1.0142] | Inconclusive |
| [Noise only · 1 × 50,000 points](quiet50.json) | 187.756 [187.310, 188.374] | 2.0231431 | 0.9985 [0.9947, 1.0034] | 0.9993 [0.9984, 1.0012] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 94.216 [93.754, 95.005] | 1.0033348 | 1.0013 [1.0003, 1.0026] | 1.0099 [1.0016, 1.0169] | Faster |

### Astropy time divided by Earlier Rust time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 126.478 [126.103, 126.926] | 0.2550697 | 0.9972 [0.9934, 1.0009] | 0.9994 [0.9951, 1.0037] | ≥100× |
| [GJ 1243 · long cadence](flare.json) | 813.149 [797.644, 818.247] | 0.2269840 | 1.0125 [1.0097, 1.0139] | 0.9945 [0.9820, 1.0078] | ≥100× |
| [KIC 9832227 · binary](binary.json) | 978.106 [963.085, 981.880] | 0.2644575 | 0.9869 [0.9859, 0.9909] | 1.0013 [0.9695, 1.0248] | ≥100× |
| [KIC 9650712 · active galaxy](agn.json) | 551.795 [550.174, 554.731] | 0.2571529 | 0.9991 [0.9940, 1.0011] | 0.9891 [0.9784, 1.0054] | ≥100× |
| [GJ 1243 flare search](gj1243.json) | 820.203 [806.203, 833.168] | 30.3274513 | 1.0026 [0.9958, 1.0090] | 1.0025 [0.9897, 1.0156] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 9.718 [9.682, 9.821] | 2.2639728 | 1.0021 [0.9978, 1.0098] | 0.9961 [0.9853, 1.0010] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 20.649 [20.074, 20.894] | 2.4035225 | 0.9963 [0.9878, 1.0027] | 1.0158 [1.0006, 1.0349] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 616.422 [609.354, 626.311] | 2.5099247 | 0.9967 [0.9943, 0.9996] | 1.0019 [0.9857, 1.0130] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 6.491 [6.460, 6.498] | 11.1619666 | 1.0070 [1.0053, 1.0102] | 0.9985 [0.9947, 1.0034] | Faster |
| [One faint interval · 1 × 50,000 points](dip50.json) | 12.965 [12.921, 13.064] | 12.1237555 | 1.0005 [0.9994, 1.0030] | 1.0013 [1.0003, 1.0026] | Faster |

## Fitting only, elapsed

Median seconds per job, including every curve in the named set. Each implementation has an independent repeat in the next column.

| Case | Astropy | Repeat | Earlier Rust | Repeat | Rastropy | Repeat |
|---|---:|---:|---:|---:|---:|---:|
| [Kepler-69 · low scatter](low.json) | 0.2571231 | 0.2575144 | 0.0020318 | 0.0020321 | 0.0010666 | 0.0010665 |
| [GJ 1243 · long cadence](flare.json) | 0.2272761 | 0.2244687 | 0.0002771 | 0.0002775 | 0.0002679 | 0.0002783 |
| [KIC 9832227 · binary](binary.json) | 0.2647398 | 0.2682544 | 0.0002696 | 0.0002698 | 0.0002700 | 0.0002693 |
| [KIC 9650712 · active galaxy](agn.json) | 0.2576366 | 0.2580149 | 0.0004645 | 0.0004696 | 0.0004640 | 0.0004645 |
| [GJ 1243 flare search](gj1243.json) | 30.3723853 | 30.2870253 | 0.0369349 | 0.0369283 | 0.0368274 | 0.0366205 |
| [Noise only · 10 × 5,000 points](noise.json) | 2.5271543 | 2.5257148 | 0.2607517 | 0.2609345 | 0.0092580 | 0.0092048 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 2.5266982 | 2.5382967 | 0.1221486 | 0.1213742 | 0.0088476 | 0.0088499 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 2.5143276 | 2.5268930 | 0.0040773 | 0.0040810 | 0.0040721 | 0.0040596 |
| [Noise only · 1 × 50,000 points](quiet50.json) | 13.2011930 | 13.1077440 | 2.0341773 | 2.0373661 | 0.0108302 | 0.0108348 |
| [One faint interval · 1 × 50,000 points](dip50.json) | 13.1382302 | 13.1413499 | 1.0141680 | 1.0130948 | 0.0107606 | 0.0106525 |

### Astropy time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 241.020 [239.286, 241.475] | 0.2560478 | 0.9972 [0.9934, 1.0009] | 1.0017 [0.9980, 1.0048] | ≥100× |
| [GJ 1243 · long cadence](flare.json) | 847.489 [819.030, 861.437] | 0.2270104 | 1.0124 [1.0097, 1.0139] | 0.9576 [0.9532, 0.9998] | ≥100× |
| [KIC 9832227 · binary](binary.json) | 979.627 [951.505, 993.573] | 0.2644705 | 0.9869 [0.9859, 0.9910] | 1.0098 [0.9910, 1.0296] | ≥100× |
| [KIC 9650712 · active galaxy](agn.json) | 555.261 [553.110, 560.181] | 0.2571726 | 0.9991 [0.9940, 1.0012] | 0.9984 [0.9820, 1.0045] | ≥100× |
| [GJ 1243 flare search](gj1243.json) | 826.846 [816.042, 835.173] | 30.3349885 | 1.0026 [0.9959, 1.0091] | 1.0016 [0.9618, 1.0208] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 273.883 [272.807, 275.740] | 2.5179352 | 1.0021 [0.9975, 1.0098] | 1.0071 [0.9897, 1.0092] | ≥100× |
| [One bright interval · 10 × 5,000 points](excursion.json) | 285.247 [282.608, 287.641] | 2.5179381 | 0.9963 [0.9878, 1.0031] | 0.9974 [0.9895, 1.0069] | ≥100× |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 619.456 [612.384, 627.397] | 2.5102843 | 0.9965 [0.9943, 0.9999] | 0.9929 [0.9763, 1.0141] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 1,219.206 [1,216.423, 1,221.151] | 13.1903642 | 1.0072 [1.0053, 1.0102] | 0.9993 [0.9985, 1.0012] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 1,231.906 [1,215.678, 1,233.606] | 13.1275712 | 1.0007 [0.9994, 1.0030] | 1.0100 [1.0016, 1.0168] | ≥100× |

### Earlier Rust time divided by Rastropy time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 1.900 [1.896, 1.909] | 0.0009627 | 0.9995 [0.9949, 1.0038] | 1.0017 [0.9980, 1.0048] | Faster |
| [GJ 1243 · long cadence](flare.json) | 1.029 [1.003, 1.044] | 0.0000079 | 0.9944 [0.9821, 1.0079] | 0.9576 [0.9532, 0.9998] | Inconclusive |
| [KIC 9832227 · binary](binary.json) | 0.992 [0.981, 1.011] | -0.0000023 | 1.0011 [0.9698, 1.0246] | 1.0098 [0.9910, 1.0296] | Inconclusive |
| [KIC 9650712 · active galaxy](agn.json) | 1.003 [0.995, 1.016] | 0.0000015 | 0.9892 [0.9780, 1.0045] | 0.9984 [0.9820, 1.0045] | Inconclusive |
| [GJ 1243 flare search](gj1243.json) | 1.008 [0.981, 1.030] | 0.0002710 | 1.0031 [0.9897, 1.0155] | 1.0016 [0.9618, 1.0208] | Inconclusive |
| [Noise only · 10 × 5,000 points](noise.json) | 28.275 [28.182, 28.390] | 0.2515294 | 0.9961 [0.9852, 1.0018] | 1.0071 [0.9897, 1.0092] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 13.738 [13.665, 13.899] | 0.1133081 | 1.0158 [1.0005, 1.0349] | 0.9974 [0.9895, 1.0069] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 1.003 [0.992, 1.020] | 0.0000102 | 1.0020 [0.9855, 1.0128] | 0.9929 [0.9763, 1.0141] | Inconclusive |
| [Noise only · 1 × 50,000 points](quiet50.json) | 187.814 [187.377, 188.434] | 2.0233509 | 0.9984 [0.9947, 1.0034] | 0.9993 [0.9985, 1.0012] | ≥100× |
| [One faint interval · 1 × 50,000 points](dip50.json) | 94.258 [93.808, 95.049] | 1.0034627 | 1.0013 [1.0003, 1.0026] | 1.0100 [1.0016, 1.0168] | Faster |

### Astropy time divided by Earlier Rust time

| Case | Ratio [95% interval] | Saved seconds | First control | Second control | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler-69 · low scatter](low.json) | 126.630 [126.260, 127.085] | 0.2550866 | 0.9972 [0.9934, 1.0009] | 0.9995 [0.9949, 1.0038] | ≥100× |
| [GJ 1243 · long cadence](flare.json) | 819.852 [804.336, 824.846] | 0.2269995 | 1.0124 [1.0097, 1.0139] | 0.9944 [0.9821, 1.0079] | ≥100× |
| [KIC 9832227 · binary](binary.json) | 986.749 [971.498, 991.140] | 0.2644739 | 0.9869 [0.9859, 0.9910] | 1.0011 [0.9698, 1.0246] | ≥100× |
| [KIC 9650712 · active galaxy](agn.json) | 554.552 [552.911, 557.471] | 0.2571688 | 0.9991 [0.9940, 1.0012] | 0.9892 [0.9780, 1.0045] | ≥100× |
| [GJ 1243 flare search](gj1243.json) | 820.455 [806.529, 833.283] | 30.3351420 | 1.0026 [0.9959, 1.0091] | 1.0031 [0.9897, 1.0155] | ≥100× |
| [Noise only · 10 × 5,000 points](noise.json) | 9.702 [9.682, 9.821] | 2.2642775 | 1.0021 [0.9975, 1.0098] | 0.9961 [0.9852, 1.0018] | Faster |
| [One bright interval · 10 × 5,000 points](excursion.json) | 20.657 [20.075, 20.890] | 2.4038523 | 0.9963 [0.9878, 1.0031] | 1.0158 [1.0005, 1.0349] | Faster |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 617.059 [609.916, 626.478] | 2.5102540 | 0.9965 [0.9943, 0.9999] | 1.0020 [0.9855, 1.0128] | ≥100× |
| [Noise only · 1 × 50,000 points](quiet50.json) | 6.491 [6.460, 6.500] | 11.1632346 | 1.0072 [1.0053, 1.0102] | 0.9984 [0.9947, 1.0034] | Faster |
| [One faint interval · 1 × 50,000 points](dip50.json) | 12.966 [12.924, 13.065] | 12.1252920 | 1.0007 [0.9994, 1.0030] | 1.0013 [1.0003, 1.0026] | Faster |

## Peak memory

Maximum resident memory in MiB over each worker's lifetime, including the warmup and checks. The second value is the independent repeat. Host names identify the CPU model. Links go to the job logs.

| Workload | Batch | CPU | Astropy | Earlier Rust | Rastropy |
|---|---:|---|---:|---:|---:|
| [Kepler-69 · low scatter](low.json) | 8 | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356449) | 109.00 / 109.02 | 109.25 / 108.96 | 109.13 / 109.09 |
| [GJ 1243 · long cadence](flare.json) | 8 | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356449) | 109.11 / 109.12 | 109.31 / 109.23 | 109.41 / 109.39 |
| [KIC 9832227 · binary](binary.json) | 8 | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356449) | 109.16 / 109.20 | 109.74 / 109.62 | 109.79 / 109.83 |
| [KIC 9650712 · active galaxy](agn.json) | 8 | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356449) | 108.89 / 109.10 | 109.33 / 109.26 | 109.05 / 109.12 |
| [GJ 1243 flare search](gj1243.json) | 1 | [AMD EPYC 9V45 96-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356581) | 139.92 / 141.06 | 137.37 / 137.31 | 137.43 / 137.66 |
| [Noise only · 10 × 5,000 points](noise.json) | 3 | [AMD EPYC 9V45 96-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356656) | 106.69 / 106.41 | 108.93 / 109.16 | 108.97 / 108.86 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 3 | [AMD EPYC 9V45 96-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356656) | 106.72 / 106.77 | 109.09 / 109.07 | 109.09 / 109.06 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 3 | [AMD EPYC 9V45 96-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356656) | 106.58 / 106.72 | 109.13 / 109.16 | 109.11 / 109.18 |
| [Noise only · 1 × 50,000 points](quiet50.json) | 1 | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370357347) | 109.11 / 109.35 | 109.66 / 109.75 | 109.86 / 109.93 |
| [One faint interval · 1 × 50,000 points](dip50.json) | 1 | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50675928400/job/156370356285) | 109.38 / 109.50 | 109.94 / 109.88 | 110.23 / 110.18 |

## Candidate scores

One score evaluates one possible last block. Counts are reconstructed in [Python and NumPy](work.py) outside the clocks. Full enumeration visits all intervals. The earlier implementation visits a contiguous suffix of starts. Rastropy may begin that way, try a forward pass and resume the reverse scan. The last column includes both passes, including any discarded attempt. A forward score has extra work to maintain the possible means. These counts are neither instruction counts nor timing estimates.

| Case | Points | Curves | Blocks | Accepted / attempted | Full enumeration | Earlier Rust | New reverse | New forward | New total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Kepler-69 · low scatter](low.json) | 4,067 | 1 | 19 | 1 / 1 | 8,272,278 | 1,095,156 | 147,364 | 26,715 | 174,079 |
| [GJ 1243 · long cadence](flare.json) | 3,670 | 1 | 3,131 | 0 / 0 | 6,736,285 | 8,309 | 8,309 | 0 | 8,309 |
| [KIC 9832227 · binary](binary.json) | 4,176 | 1 | 4,157 | 0 / 0 | 8,721,576 | 8,377 | 8,377 | 0 | 8,377 |
| [KIC 9650712 · active galaxy](agn.json) | 4,084 | 1 | 234 | 0 / 0 | 8,341,570 | 114,916 | 114,916 | 0 | 114,916 |
| [GJ 1243 flare search](gj1243.json) | 434,164 | 123 | 41,182 | 0 / 0 | 2,486,485,310 | 12,702,100 | 12,702,100 | 0 | 12,702,100 |
| [Noise only · 10 × 5,000 points](noise.json) | 50,000 | 10 | 10 | 10 / 10 | 125,025,000 | 125,025,000 | 735,360 | 414,024 | 1,149,384 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 50,000 | 10 | 30 | 10 / 10 | 125,025,000 | 57,851,002 | 735,360 | 376,344 | 1,111,704 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 50,000 | 10 | 1,005 | 0 / 0 | 125,025,000 | 1,324,827 | 1,324,827 | 0 | 1,324,827 |
| [Noise only · 1 × 50,000 points](quiet50.json) | 50,000 | 1 | 1 | 1 / 1 | 1,250,025,000 | 1,250,025,000 | 73,536 | 528,094 | 601,630 |
| [One faint interval · 1 × 50,000 points](dip50.json) | 50,000 | 1 | 3 | 1 / 1 | 1,250,025,000 | 623,400,717 | 73,536 | 511,820 | 585,356 |

## Detection and recovery

All three implementations gave the answers below. For the three sets of shorter simulations the middle columns count exact internal boundary matches, missed changes and additional fitted changes. The two endpoints are excluded.

| Simulation | Exact | Missed | Additional |
|---|---:|---:|---:|
| [Noise only · 10 × 5,000 points](noise.json) | 0 | 0 | 0 |
| [One bright interval · 10 × 5,000 points](excursion.json) | 20 | 0 | 0 |
| [Frequent changes · 10 × 5,000 points](frequent.json) | 990 | 0 | 5 |

For the two long simulations each index is the first sample of a new block. The final index is one beyond the last observation. Indices start at zero.

| Simulation | Injected boundaries | Returned indices |
|---|---|---|
| [Noise only · 1 × 50,000 points](quiet50.json) | [] | [0, 50000] |
| [One faint interval · 1 × 50,000 points](dip50.json) | [23500, 23680] | [0, 23500, 23688, 50000] |

The GJ 1243 flare search returned 5,974 candidates. It matched 4,527 of 6,107 labels by overlap and 1,347 under the stricter test. See the [original detector comparison](../populations/README.md) for definitions, shifted controls and alternative detectors. Other observed series are unlabeled here. A fitted change alone is not evidence of a flare.
