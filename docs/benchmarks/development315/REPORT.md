# HI4PI spatial smoothing from FITS to FITS

[Protocol](METHOD.md) · [Second campaign](REPEAT.md) · [Parity limits](PROOF.md)

Each cell gives a median over 12 rounds. Timings include FITS input,
selection, one Gaussian filter per valid spatial plane and a new FITS
output file. The other control uses NumPy to reuse the spectrum and
weights on this particular data layout. Ratios summarize paired visits
with 95% bootstrap intervals. A ratio above one favors Rastropy.
The two builds ran on different hosts. Compare arms within a row.

## Revised build

[Source](https://github.com/BowangLan/rastropy/tree/3292d0146382c15d33c9511812d9dc12f2d182f1) · [Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50218687689)

### Elapsed milliseconds

| Input | Processed planes | Stock | Repeat | NumPy reuse | Rastropy |
|---|---:|---:|---:|---:|---:|
| [medium](medium.json) | 32 / 32 | 100.650 | 100.029 | 61.174 | 62.312 |
| [large](large.json) | 225 / 225 | 562.366 | 563.245 | 251.572 | 268.039 |
| [super](super.json) | 381 / 450 | 838.346 | 854.106 | 370.948 | 388.316 |

| Input | Stock / Rastropy | NumPy / Rastropy | Stock / repeat | vs stock | vs NumPy |
|---|---|---|---|---|---|
| medium | 1.628× [1.620, 1.670] | 0.982× [0.968, 0.989] | 1.013× [1.006, 1.023] | Faster | Inconclusive |
| large | 2.109× [2.089, 2.115] | 0.940× [0.938, 0.943] | 0.995× [0.991, 1.003] | Faster | Slower |
| super | 2.162× [2.154, 2.166] | 0.956× [0.952, 0.958] | 0.982× [0.979, 0.983] | Faster | Inconclusive |

### CPU time and memory

Each pair shows median CPU milliseconds and peak process RSS in MiB.
Peaks include warmup, setup and validation.

| Input | Processor | Stock | Repeat | NumPy reuse | Rastropy |
|---|---|---:|---:|---:|---:|
| medium | AMD EPYC 7763 64-Core Processor | 100.65 / 187.4 | 100.02 / 187.5 | 61.18 / 187.9 | 62.32 / 187.6 |
| large | INTEL(R) XEON(R) PLATINUM 8573C | 562.34 / 217.5 | 563.24 / 217.7 | 251.55 / 220.9 | 268.01 / 224.5 |
| super | AMD EPYC 7763 64-Core Processor | 838.28 / 323.7 | 854.07 / 324.0 | 370.93 / 327.2 | 388.31 / 328.6 |

## Initial build

[Source](https://github.com/BowangLan/rastropy/tree/65d3b5228bea7bc44cf870342a30b6dab8baf0e6) · [Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50217834698)

### Elapsed milliseconds

| Input | Processed planes | Stock | Repeat | NumPy reuse | Rastropy |
|---|---:|---:|---:|---:|---:|
| [medium](initial/medium.json) | 32 / 32 | 105.336 | 108.780 | 64.221 | 66.241 |
| [large](initial/large.json) | 225 / 225 | 460.332 | 441.267 | 208.863 | 218.596 |
| [super](initial/super.json) | 381 / 450 | 658.699 | 664.951 | 291.489 | 315.779 |

| Input | Stock / Rastropy | NumPy / Rastropy | Stock / repeat | vs stock | vs NumPy |
|---|---|---|---|---|---|
| medium | 1.591× [1.566, 1.601] | 0.971× [0.961, 0.976] | 0.971× [0.958, 0.991] | Faster | Inconclusive |
| large | 2.110× [2.093, 2.119] | 0.957× [0.953, 0.960] | 1.043× [1.039, 1.048] | Faster | Inconclusive |
| super | 2.088× [2.085, 2.089] | 0.923× [0.921, 0.925] | 0.990× [0.989, 0.991] | Faster | Slower |

### CPU time and memory

Each pair shows median CPU milliseconds and peak process RSS in MiB.
Peaks include warmup, setup and validation.

| Input | Processor | Stock | Repeat | NumPy reuse | Rastropy |
|---|---|---:|---:|---:|---:|
| medium | AMD EPYC 7763 64-Core Processor | 105.33 / 187.4 | 108.77 / 187.5 | 64.22 / 187.4 | 66.24 / 187.4 |
| large | Intel(R) Xeon(R) 6975P-C | 460.31 / 217.9 | 441.24 / 217.8 | 208.85 / 220.9 | 218.59 / 224.8 |
| super | AMD EPYC 9V74 80-Core Processor | 658.67 / 324.2 | 664.92 / 323.8 | 291.49 / 327.1 | 315.76 / 328.7 |
