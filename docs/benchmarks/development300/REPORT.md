# HI4PI maps and the FITS cube tutorial

Times are medians in milliseconds. Ratios use matched visits within each
round. Brackets give 95% paired bootstrap intervals. A larger ratio
favors the implementation in the denominator. Every result requires a
stock control interval inside 0.95–1.05× to claim a gain or regression.

## Tutorial with rendering

Eight scored rounds per variant. Current uses the five existing scopes
and the new moment scope. Previous uses the same binary with just the
five earlier scopes. Both variants exclude the ESA query and download.
The second uses a different infrared observation from the original tutorial.
The hosted [HHLI job](https://github.com/BowangLan/rastropy/actions/runs/50042982890/job/154269678207) timed out connecting to IRSA before any visit.
Its entire measurement ran locally on a shared host using pinned inputs.
Short validation jobs ran on another core during the first round. The other four
jobs ran on GitHub. No ratio combines times from different jobs.

### Analysis and rendering

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| H I through the velocity plot | 311.96 | 317.63 | 0.984× [0.978, 0.994] | 0.998× [0.997, 1.002] | Inconclusive |
| H I and Herschel comparison | 15265.66 | 14180.78 | 1.082× [0.981, 1.202] | 1.098× [0.978, 1.148] | Unstable control |

### Incremental effect of the moment scope

| Workload | Previous ms | Current ms | Previous / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| H I through the velocity plot | 325.13 | 317.63 | 1.025× [1.021, 1.036] | 0.998× [0.997, 1.002] | Inconclusive |
| H I and Herschel comparison | 15335.15 | 14180.78 | 1.087× [0.991, 1.184] | 1.098× [0.978, 1.148] | Unstable control |

### H I before final drawing

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| H I through the velocity plot | 164.18 | 166.69 | 0.988× [0.980, 1.004] | 1.000× [0.996, 1.011] | Inconclusive |
| H I and Herschel comparison | 699.27 | 696.15 | 1.003× [0.923, 1.203] | 0.951× [0.898, 1.107] | Unstable control |

### Final drawing and scope exit

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| H I through the velocity plot | 147.93 | 150.85 | 0.982× [0.976, 0.984] | 0.998× [0.992, 1.002] | Inconclusive |
| H I and Herschel comparison | 11486.78 | 10459.99 | 1.059× [1.006, 1.218] | 1.075× [0.979, 1.154] | Unstable control |

## Three maps per visit

Twelve scored rounds per volume. Only the new scope is active. The
complete clock includes reading the full file, selection, velocity
conversion and making all three public projections. The inner clock
includes moment0, moment1 and linewidth_sigma. Each method has its
own reference. The three volumes overlap. Automatic selects the cube
method at all three sizes. The narrower cuts still read the same input.

### FITS to three maps · Automatic

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| 489,516 voxels | 51.71 | 31.79 | 1.645× [1.616, 1.655] | 0.985× [0.970, 1.002] | Gain |
| 5,085,000 voxels | 159.45 | 68.30 | 2.310× [2.267, 2.375] | 1.001× [0.997, 1.010] | Gain |
| 10,125,000 voxels | 453.55 | 88.91 | 5.105× [5.067, 5.165] | 1.007× [0.997, 1.016] | Gain |

### FITS to three maps · One channel at a time

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| 489,516 voxels | 38.14 | 26.48 | 1.445× [1.401, 1.471] | 0.993× [0.976, 1.021] | Gain |
| 5,085,000 voxels | 92.45 | 60.92 | 1.508× [1.498, 1.527] | 0.995× [0.986, 1.006] | Gain |
| 10,125,000 voxels | 154.40 | 84.29 | 1.827× [1.811, 1.843] | 0.992× [0.987, 1.001] | Gain |

### FITS to three maps · One sightline at a time

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| 489,516 voxels | 87.15 | 27.24 | 3.248× [3.145, 3.270] | 0.998× [0.980, 1.023] | Gain |
| 5,085,000 voxels | 938.86 | 98.30 | 9.560× [9.376, 9.854] | 0.999× [0.997, 1.003] | Gain |
| 10,125,000 voxels | 928.76 | 99.11 | 9.323× [9.220, 9.443] | 1.001× [0.994, 1.003] | Gain |

### Map computation alone · Automatic

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| 489,516 voxels | 37.67 | 14.42 | 2.631× [2.598, 2.657] | 0.985× [0.965, 1.002] | Gain |
| 5,085,000 voxels | 143.19 | 47.83 | 2.953× [2.901, 3.033] | 1.001× [0.994, 1.009] | Gain |
| 10,125,000 voxels | 439.87 | 71.43 | 6.161× [6.116, 6.248] | 1.007× [0.997, 1.016] | Gain |

### Map computation alone · One channel at a time

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| 489,516 voxels | 25.55 | 13.89 | 1.841× [1.811, 1.887] | 0.997× [0.973, 1.024] | Gain |
| 5,085,000 voxels | 77.61 | 46.62 | 1.662× [1.656, 1.684] | 0.997× [0.990, 1.007] | Gain |
| 10,125,000 voxels | 142.52 | 72.31 | 1.964× [1.945, 1.984] | 0.993× [0.986, 1.000] | Gain |

### Map computation alone · One sightline at a time

| Workload | Stock ms | Current ms | Stock / current | Stock / control | Result |
|---|---:|---:|---:|---:|---|
| 489,516 voxels | 74.74 | 14.72 | 5.155× [4.921, 5.176] | 0.995× [0.980, 1.025] | Gain |
| 5,085,000 voxels | 923.93 | 84.00 | 11.023× [10.822, 11.425] | 0.999× [0.997, 1.003] | Gain |
| 10,125,000 voxels | 917.02 | 87.33 | 10.425× [10.325, 10.583] | 1.001× [0.994, 1.003] | Gain |

## Resources

Each job uses one CPU. Peak RSS is the median process high-water mark
in MiB, including imports and verification. For map jobs this spans all
three methods. CPU seconds sum their complete timed operations per
visit before taking the median. The guide observer reports wall time only.

| Job | CPU model | Stock MiB | Current MiB | Stock CPU s | Current CPU s |
|---|---|---:|---:|---:|---:|
| tutorial | AMD EPYC 9V45 96-Core Processor | 298.1 | 300.8 | — | — |
| hhli | AMD EPYC Processor (with IBPB) | 719.2 | 722.0 | — | — |
| medium | AMD EPYC 9V45 96-Core Processor | 184.2 | 171.4 | 0.177 | 0.085 |
| large | AMD EPYC 9V74 80-Core Processor | 349.9 | 189.2 | 1.193 | 0.228 |
| super | Intel(R) Xeon(R) 6975P-C | 503.5 | 235.5 | 1.533 | 0.272 |

## Parity and controls

All 189 visits matched the selected stock observations within their
own job and strategy. The nine map combinations cover 117 worker
visits. The two tutorial variants cover 72. The first round of each
job recorded dispatch. It contributes no timed pairs. See the
[method](METHOD.md) and [limits of the proof](PROOF.md).

| Workload | Study warnings | Preflight warnings | Fields differing between stock runs |
|---|---:|---:|---|
| hhli · guide | 21 | 21 | None |
| large · auto | 0 | 0 | None |
| large · slice | 0 | 0 | None |
| large · ray | 0 | 0 | None |
| medium · auto | 0 | 0 | None |
| medium · slice | 0 | 0 | None |
| medium · ray | 0 | 0 | None |
| super · auto | 0 | 0 | None |
| super · slice | 0 | 0 | None |
| super · ray | 0 | 0 | None |
| tutorial · guide | 2 | 9 | warnings |

Local preflight times are excluded. Each comparison uses the full
ordered warning list from that job. Cross-host hashes only identify
which recorded fields differ. Full state and cross-host numerical
equivalence remain unproved.

[Measured revision](https://github.com/BowangLan/rastropy/tree/10b4d1cd4f6e3cc90bbe61ce3e6c61273f763411) · [Checksums](pins.json) · [Raw observations and reruns](README.md)
