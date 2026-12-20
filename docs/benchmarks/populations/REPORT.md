# Time and signal recovery by workload

[Summary](README.md) · [Protocol](METHOD.md) · [Verifier](verify.py) · [Interactive chart](compare.html) · [Candidate counts](candidates.json)

Total includes file input or simulation, fitting, detection where applicable and ECSV output. Fit covers the calls to `bayesian_blocks`. Clock values are median seconds except for paired differences, shown in milliseconds. Brackets give 95% intervals for paired statistics. A withheld estimate failed at least one repeat check. See the raw files for all individual visits.

## Measured time

| Case | Stage | Astropy (s) | Repeat | Rastropy (s) | Repeat | Ratio | Saved (ms) | Decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| [gj1243](gj1243.json) | wall | 56.590938 | 56.556056 | 0.227585 | 0.230505 | 247.29 [245.44, 251.02] | 56363.039 [56135.177, 56634.355] | Faster |
| [gj1243](gj1243.json) | cpu | 56.577461 | 56.542745 | 0.227574 | 0.230486 | 247.26 [245.39, 250.97] | 56349.574 [56125.815, 56623.445] | Faster |
| [gj1243](gj1243.json) | fit_wall | 56.406783 | 56.374119 | 0.046666 | 0.047399 | 1209.74 [1190.62, 1212.93] | 56360.510 [56132.449, 56634.580] | Faster |
| [gj1243](gj1243.json) | fit_cpu | 56.393314 | 56.360818 | 0.046657 | 0.047403 | 1209.60 [1190.35, 1212.63] | 56347.042 [56123.075, 56620.985] | Faster |
| [low](low.json) | wall | 0.381682 | 0.376812 | 0.011045 | 0.011027 | 34.46 [34.37, 34.68] | 370.520 [369.036, 371.930] | Faster |
| [low](low.json) | cpu | 0.381654 | 0.376798 | 0.011048 | 0.011030 | 34.45 [34.36, 34.67] | 370.490 [369.027, 371.920] | Faster |
| [low](low.json) | fit_wall | 0.372594 | 0.367851 | 0.002309 | 0.002316 | 161.46 [160.10, 162.25] | 370.283 [368.748, 371.442] | Faster |
| [low](low.json) | fit_cpu | 0.372568 | 0.367832 | 0.002311 | 0.002318 | 161.28 [159.93, 162.04] | 370.255 [368.736, 371.435] | Faster |
| [flare](flare.json) | wall | 0.349587 | 0.349604 | 0.021353 | 0.021164 | 16.35 [16.22, 16.42] | 328.395 [326.289, 328.965] | Faster |
| [flare](flare.json) | cpu | 0.349573 | 0.349594 | 0.021355 | 0.021166 | 16.34 [16.21, 16.42] | 328.378 [326.280, 328.948] | Faster |
| [flare](flare.json) | fit_wall | 0.327725 | 0.327944 | 0.000323 | 0.000314 | 1022.27 [979.86, 1050.05] | 327.403 [325.503, 328.736] | Faster |
| [flare](flare.json) | fit_cpu | 0.327712 | 0.327929 | 0.000326 | 0.000317 | 1014.05 [972.29, 1041.83] | 327.387 [325.495, 328.713] | Faster |
| [binary](binary.json) | wall | 0.407265 | 0.403939 | 0.025328 | 0.025284 | 16.09 [16.01, 16.16] | 381.930 [379.960, 383.611] | Faster |
| [binary](binary.json) | cpu | 0.407237 | 0.403910 | 0.025325 | 0.025287 | 16.09 [16.01, 16.16] | 381.901 [379.934, 383.583] | Faster |
| [binary](binary.json) | fit_wall | 0.381678 | 0.378117 | 0.000320 | 0.000306 | 1196.76 [1187.95, 1230.40] | 381.359 [379.582, 382.949] | Withheld |
| [binary](binary.json) | fit_cpu | 0.381651 | 0.378115 | 0.000322 | 0.000309 | 1186.82 [1179.08, 1220.24] | 381.328 [379.565, 382.937] | Withheld |
| [agn](agn.json) | wall | 0.381145 | 0.381019 | 0.010074 | 0.009903 | 37.74 [37.45, 38.20] | 371.078 [368.171, 372.172] | Faster |
| [agn](agn.json) | cpu | 0.381129 | 0.381004 | 0.010076 | 0.009905 | 37.73 [37.44, 38.19] | 371.044 [368.149, 372.154] | Faster |
| [agn](agn.json) | fit_wall | 0.371383 | 0.371211 | 0.000527 | 0.000533 | 705.14 [690.90, 710.49] | 370.848 [368.118, 372.002] | Faster |
| [agn](agn.json) | fit_cpu | 0.371368 | 0.371198 | 0.000530 | 0.000536 | 701.87 [687.62, 707.23] | 370.830 [368.097, 371.985] | Faster |
| [xray](xray.json) | wall | 0.459258 | 0.458440 | 0.096334 | 0.096091 | 4.75 [4.74, 4.80] | 363.199 [360.597, 365.211] | Faster |
| [xray](xray.json) | cpu | 0.459226 | 0.458432 | 0.096328 | 0.096093 | 4.75 [4.74, 4.80] | 363.163 [360.584, 365.173] | Faster |
| [xray](xray.json) | fit_wall | 0.364367 | 0.363983 | 0.001854 | 0.001846 | 196.22 [195.30, 197.96] | 362.527 [360.972, 365.223] | Faster |
| [xray](xray.json) | fit_cpu | 0.364344 | 0.363978 | 0.001856 | 0.001849 | 195.92 [194.93, 197.64] | 362.501 [360.972, 365.185] | Faster |
| [wise](wise.json) | wall | 0.007489 | 0.007499 | 0.004030 | 0.004016 | 1.88 [1.84, 1.88] | 3.497 [3.422, 3.541] | Faster |
| [wise](wise.json) | cpu | 0.007491 | 0.007499 | 0.004033 | 0.004019 | 1.87 [1.84, 1.88] | 3.497 [3.422, 3.541] | Faster |
| [wise](wise.json) | fit_wall | 0.003623 | 0.003587 | 0.000111 | 0.000109 | 32.73 [32.24, 33.46] | 3.513 [3.496, 3.527] | Faster |
| [wise](wise.json) | fit_cpu | 0.003625 | 0.003589 | 0.000113 | 0.000111 | 32.23 [31.79, 32.91] | 3.513 [3.497, 3.528] | Faster |
| [noise](noise.json) | wall | 4.140911 | 4.165314 | 0.394843 | 0.395077 | 10.50 [10.45, 10.54] | 3746.423 [3727.404, 3767.287] | Faster |
| [noise](noise.json) | cpu | 4.140521 | 4.164887 | 0.394784 | 0.395050 | 10.50 [10.45, 10.53] | 3746.067 [3727.033, 3765.071] | Faster |
| [noise](noise.json) | fit_wall | 4.138131 | 4.162472 | 0.392062 | 0.392252 | 10.56 [10.52, 10.61] | 3746.401 [3727.374, 3766.793] | Faster |
| [noise](noise.json) | fit_cpu | 4.137740 | 4.162047 | 0.392003 | 0.392237 | 10.56 [10.52, 10.60] | 3746.043 [3727.002, 3764.612] | Faster |
| [excursion](excursion.json) | wall | 4.184767 | 4.156606 | 0.185015 | 0.185057 | 22.66 [22.59, 22.95] | 3999.814 [3992.427, 4054.039] | Faster |
| [excursion](excursion.json) | cpu | 4.184406 | 4.156228 | 0.185007 | 0.185039 | 22.66 [22.59, 22.95] | 3999.475 [3992.064, 4053.641] | Faster |
| [excursion](excursion.json) | fit_wall | 4.181897 | 4.153688 | 0.182011 | 0.182119 | 23.01 [22.94, 23.30] | 3999.911 [3992.412, 4054.048] | Faster |
| [excursion](excursion.json) | fit_cpu | 4.181538 | 4.153311 | 0.182004 | 0.182114 | 23.01 [22.94, 23.30] | 3999.572 [3992.049, 4053.649] | Faster |
| [frequent](frequent.json) | wall | 4.043233 | 4.104881 | 0.011983 | 0.011799 | 339.06 [336.13, 342.87] | 4031.416 [4017.446, 4055.037] | Faster |
| [frequent](frequent.json) | cpu | 4.042864 | 4.104545 | 0.011981 | 0.011802 | 339.08 [336.14, 342.74] | 4031.054 [4017.085, 4051.906] | Faster |
| [frequent](frequent.json) | fit_wall | 4.037652 | 4.099275 | 0.006351 | 0.006255 | 637.15 [630.21, 643.03] | 4031.332 [4017.327, 4054.936] | Faster |
| [frequent](frequent.json) | fit_cpu | 4.037284 | 4.098940 | 0.006347 | 0.006258 | 636.82 [633.31, 642.66] | 4030.972 [4016.968, 4051.808] | Faster |

## Repeat checks

For each method, divide the first process time by the independent repeat from the same round. Require both 95% intervals inside [0.95, 1.05].

| Case | Clock | Astropy ÷ repeat | Rastropy ÷ repeat | Qualified at ≥100× |
|---|---|---:|---:|---|
| gj1243 | wall | 1.0018 [0.9972, 1.0039] | 0.9891 [0.9828, 1.0091] | yes |
| gj1243 | cpu | 1.0018 [0.9973, 1.0040] | 0.9891 [0.9829, 1.0088] | yes |
| gj1243 | fit_wall | 1.0018 [0.9972, 1.0040] | 0.9892 [0.9767, 1.0061] | yes |
| gj1243 | fit_cpu | 1.0018 [0.9972, 1.0041] | 0.9892 [0.9767, 1.0062] | yes |
| low | wall | 1.0072 [1.0008, 1.0165] | 1.0007 [0.9921, 1.0109] | no |
| low | cpu | 1.0072 [1.0008, 1.0166] | 1.0007 [0.9922, 1.0109] | no |
| low | fit_wall | 1.0069 [1.0003, 1.0164] | 0.9981 [0.9931, 1.0030] | yes |
| low | fit_cpu | 1.0069 [1.0003, 1.0165] | 0.9981 [0.9931, 1.0030] | yes |
| flare | wall | 0.9973 [0.9920, 0.9991] | 1.0091 [1.0054, 1.0127] | no |
| flare | cpu | 0.9973 [0.9919, 0.9991] | 1.0092 [1.0055, 1.0127] | no |
| flare | fit_wall | 0.9963 [0.9911, 0.9998] | 1.0237 [0.9840, 1.0493] | yes |
| flare | fit_cpu | 0.9964 [0.9911, 0.9999] | 1.0242 [0.9841, 1.0493] | yes |
| binary | wall | 1.0096 [1.0041, 1.0149] | 1.0015 [0.9945, 1.0064] | no |
| binary | cpu | 1.0095 [1.0041, 1.0148] | 1.0015 [0.9945, 1.0064] | no |
| binary | fit_wall | 1.0104 [1.0051, 1.0161] | 1.0334 [0.9938, 1.0587] | no |
| binary | fit_cpu | 1.0104 [1.0052, 1.0160] | 1.0335 [0.9943, 1.0575] | no |
| agn | wall | 0.9988 [0.9919, 1.0039] | 1.0164 [1.0088, 1.0212] | no |
| agn | cpu | 0.9987 [0.9919, 1.0039] | 1.0164 [1.0088, 1.0210] | no |
| agn | fit_wall | 0.9988 [0.9919, 1.0040] | 0.9842 [0.9733, 1.0112] | yes |
| agn | fit_cpu | 0.9988 [0.9919, 1.0040] | 0.9847 [0.9745, 1.0112] | yes |
| xray | wall | 1.0046 [0.9948, 1.0086] | 1.0027 [0.9998, 1.0049] | no |
| xray | cpu | 1.0045 [0.9948, 1.0086] | 1.0028 [0.9998, 1.0048] | no |
| xray | fit_wall | 1.0060 [0.9924, 1.0108] | 1.0039 [0.9977, 1.0104] | yes |
| xray | fit_cpu | 1.0060 [0.9924, 1.0109] | 1.0040 [0.9978, 1.0104] | yes |
| wise | wall | 1.0020 [0.9958, 1.0129] | 0.9989 [0.9940, 1.0100] | no |
| wise | cpu | 1.0020 [0.9958, 1.0129] | 0.9990 [0.9941, 1.0100] | no |
| wise | fit_wall | 1.0170 [1.0067, 1.0261] | 1.0003 [0.9856, 1.0379] | no |
| wise | fit_cpu | 1.0171 [1.0067, 1.0283] | 1.0016 [0.9869, 1.0399] | no |
| noise | wall | 0.9936 [0.9891, 1.0029] | 0.9988 [0.9977, 0.9997] | no |
| noise | cpu | 0.9936 [0.9898, 1.0025] | 0.9987 [0.9977, 0.9997] | no |
| noise | fit_wall | 0.9936 [0.9891, 1.0028] | 0.9988 [0.9978, 0.9998] | no |
| noise | fit_cpu | 0.9936 [0.9897, 1.0024] | 0.9987 [0.9978, 0.9998] | no |
| excursion | wall | 1.0081 [1.0051, 1.0173] | 0.9986 [0.9978, 1.0014] | no |
| excursion | cpu | 1.0081 [1.0051, 1.0173] | 0.9986 [0.9977, 1.0015] | no |
| excursion | fit_wall | 1.0081 [1.0051, 1.0173] | 0.9986 [0.9977, 1.0013] | no |
| excursion | fit_cpu | 1.0081 [1.0051, 1.0173] | 0.9987 [0.9977, 1.0013] | no |
| frequent | wall | 0.9847 [0.9787, 0.9909] | 1.0126 [0.9979, 1.0223] | yes |
| frequent | cpu | 0.9847 [0.9787, 0.9902] | 1.0091 [0.9978, 1.0173] | yes |
| frequent | fit_wall | 0.9847 [0.9787, 0.9909] | 1.0145 [1.0012, 1.0191] | yes |
| frequent | fit_cpu | 0.9846 [0.9787, 0.9902] | 1.0143 [0.9974, 1.0188] | yes |

## Process peaks and dispatch

Maximum per-process RSS in MiB includes imports and verification. Each accelerated process made the listed number of native calls per scored round. Neither original process imported Rastropy. Both accelerated processes had zero fallbacks. All output checks also passed in warm-up.

| Run | Model | Rounds | Calls | Astropy | Repeat | Rastropy | Repeat |
|---|---|---:|---:|---:|---:|---:|---:|
| [gj1243](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317636803) | AMD EPYC 7763 64-Core Processor | 12 | 123 | 131.41 | 131.48 | 134.36 | 134.30 |
| [low](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637072) | AMD EPYC 7763 64-Core Processor | 24 | 1 | 108.59 | 109.23 | 108.54 | 108.50 |
| [flare](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637072) | AMD EPYC 7763 64-Core Processor | 24 | 1 | 108.55 | 109.19 | 108.77 | 108.70 |
| [binary](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637072) | AMD EPYC 7763 64-Core Processor | 24 | 1 | 109.00 | 109.19 | 109.05 | 108.79 |
| [agn](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637072) | AMD EPYC 7763 64-Core Processor | 24 | 1 | 108.47 | 109.20 | 108.35 | 108.47 |
| [xray](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637072) | AMD EPYC 7763 64-Core Processor | 24 | 2 | 119.79 | 120.39 | 122.65 | 122.59 |
| [wise](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637072) | AMD EPYC 7763 64-Core Processor | 24 | 2 | 108.64 | 109.20 | 108.54 | 108.57 |
| [noise](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637068) | INTEL(R) XEON(R) PLATINUM 8573C | 12 | 10 | 109.76 | 110.69 | 109.79 | 109.79 |
| [excursion](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637068) | INTEL(R) XEON(R) PLATINUM 8573C | 12 | 10 | 110.46 | 110.40 | 109.73 | 109.63 |
| [frequent](https://github.com/BowangLan/rastropy/actions/runs/50659093138/job/156317637068) | INTEL(R) XEON(R) PLATINUM 8573C | 12 | 10 | 110.82 | 110.52 | 109.77 | 109.82 |

## Segmentation and amount of work

Blocks are summed across series. Candidate scores are reconstructed outside the clocks by [following the discard decisions](pruning.py) with NumPy. Each predicted partition must match the host output bytes. The count concerns the Gaussian recurrence only. NEOWISE uses a different prior and Chandra uses a different fitness.

| Case | Data | Blocks | Scores evaluated | All possible | Evaluated (%) |
|---|---|---:|---:|---:|---:|
| gj1243 | 434,164 samples · 123 segments | 41,182 | 12,702,100 | 2,486,485,310 | 0.5108 |
| low | 4,067 points · quarter 10 | 19 | 1,095,156 | 8,272,278 | 13.2389 |
| flare | 3,670 points · quarter 10 | 3,131 | 8,309 | 6,736,285 | 0.1233 |
| binary | 4,176 points · quarter 10 | 4,157 | 8,377 | 8,721,576 | 0.0960 |
| agn | 4,084 points · quarter 10 | 234 | 114,916 | 8,341,570 | 1.3776 |
| xray | 4,382 photons · two apertures | 7 | — | — | — |
| wise | 22 visits per band · W1 and W2 | 34 | — | — | — |
| noise | 10 simulations · 5,000 samples each | 10 | 125,025,000 | 125,025,000 | 100.0000 |
| excursion | 10 simulations · 5,000 samples each | 30 | 57,851,002 | 125,025,000 | 46.2715 |
| frequent | 10 simulations · 5,000 samples each | 1,005 | 1,324,827 | 125,025,000 | 1.0596 |

## Flare recovery

The table uses one prediction per match. Main strata use the two-sample rule. The stricter rule adds an overlap requirement and repeats the one-to-one assignment. The rotation check only concerns the loose match.

| Measure | Blocks with either solver | Individual threshold |
|---|---:|---:|
| Two common samples | 4,527/6,107 (74.13%) | 4,835/6,107 (79.17%) |
| Also ≥50% overlap | 1,347/6,107 (22.06%) | 1,134/6,107 (18.57%) |
| Matched fraction of candidates | 4,527/5,974 (75.78%) | 4,835/8,070 (59.91%) |
| Stricter fraction of candidates | 1,347/5,974 (22.55%) | 1,134/8,070 (14.05%) |
| Rotation control, fraction of catalog | 1,851/6,107 (30.31%) | 2,054/6,107 (33.63%) |
| At least four human identifications | 4,245/5,108 (83.10%) | 4,486/5,108 (87.82%) |
| Fewer than four | 282/999 (28.23%) | 349/999 (34.93%) |
| At least 20 minutes | 1,669/1,753 (95.21%) | 1,711/1,753 (97.60%) |
| Under 20 minutes | 2,858/4,354 (65.64%) | 3,124/4,354 (71.75%) |
| Complex | 869/945 (91.96%) | 902/945 (95.45%) |
| Classical | 3,658/5,162 (70.86%) | 3,933/5,162 (76.19%) |

The threshold baseline has no segmentation and produces different candidate ranges. Its median costs, controls and peaks are shown separately. It does not enter an Astropy speed comparison.

| Clock | Threshold (s) | Repeat (s) | Ratio | Stable |
|---|---:|---:|---:|---|
| wall | 0.198700 | 0.195964 | 1.0156 [0.9837, 1.0253] | yes |
| cpu | 0.198698 | 0.195957 | 1.0154 [0.9836, 1.0253] | yes |

Peak memory was 131.91 MiB and 131.89 MiB for the repeat.
