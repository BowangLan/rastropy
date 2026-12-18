# H.E.S.S. spectra and sensitivity searches

[Measured revision](https://github.com/BowangLan/rastropy/tree/26d45d7a84b0172829e0c8efca9e2f5037f728aa) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/50249241503) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Both stock arms run the original packages. Prior uses sensitivity, shared
covariance and WStat acceleration. Grid also batches sensitivity trials.
Each row includes the rows below it within that table. Each time is a
median. Ratios use within-host pairs with 95% bootstrap intervals.
Control is Stock / Repeat. The final columns compare Grid with stock (A)
and Prior (C).
A noisy stock repeat disqualifies that comparison.

## Elapsed seconds

| Task | Stock | Repeat | Prior | Grid | Stock / grid | Prior / grid | Control | vs A | vs C |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 98.958 | 99.355 | 15.694 | 13.618 | 7.257× [7.125, 7.482] | 1.147× [1.136, 1.166] | 0.997× [0.989, 1.011] | Faster | Faster |
| Both flux estimates | 91.335 | 91.691 | 8.846 | 6.791 | 13.429× [13.044, 13.914] | 1.296× [1.276, 1.334] | 0.997× [0.988, 1.012] | Faster | Faster |
| 41 sensitivity searches | 64.293 | 64.553 | 3.302 | 1.284 | 50.286× [49.519, 50.886] | 2.575× [2.527, 2.691] | 0.997× [0.987, 1.012] | Faster | Faster |

## Process CPU seconds

| Task | Stock | Repeat | Prior | Grid | Stock / grid | Prior / grid | Control | vs A | vs C |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 98.943 | 99.344 | 15.690 | 13.615 | 7.258× [7.126, 7.485] | 1.147× [1.137, 1.167] | 0.997× [0.989, 1.011] | Faster | Faster |
| Both flux estimates | 91.321 | 91.682 | 8.845 | 6.789 | 13.427× [13.050, 13.928] | 1.296× [1.275, 1.334] | 0.997× [0.988, 1.011] | Faster | Faster |
| 41 sensitivity searches | 64.288 | 64.544 | 3.302 | 1.284 | 50.281× [49.518, 50.877] | 2.575× [2.526, 2.691] | 0.997× [0.987, 1.012] | Faster | Faster |

## Individual jobs

Each link includes the four warmups and four timed processes.
The first four numbers are elapsed seconds for the complete tutorial.
Peak process RSS in MiB follows the same order. The final columns count
grid, scalar Rust and reference evaluations in the timed Grid process.

| Job | CPU | Stock | Repeat | Prior | Grid | MiB | Batch | Scalar | Reference |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| [0](slot0.json) | AMD EPYC 9V74 80-Core Processor | 130.881 | 132.374 | 20.405 | 17.493 | 284.7 / 284.3 / 292.1 / 294.6 | 4,121 | 400 | 82 |
| [1](slot1.json) | Intel(R) Xeon(R) 6975P-C | 91.767 | 91.894 | 14.644 | 12.671 | 284.5 / 284.7 / 295.3 / 294.5 | 4,121 | 406 | 82 |
| [2](slot2.json) | Intel(R) Xeon(R) 6975P-C | 92.004 | 91.388 | 14.371 | 12.564 | 284.7 / 284.6 / 294.7 / 294.4 | 4,121 | 406 | 82 |
| [3](slot3.json) | INTEL(R) XEON(R) PLATINUM 8573C | 120.713 | 121.740 | 19.253 | 16.943 | 284.6 / 284.5 / 295.0 / 294.3 | 4,121 | 406 | 82 |
| [4](slot4.json) | INTEL(R) XEON(R) PLATINUM 8573C | 105.911 | 106.323 | 16.745 | 14.565 | 284.2 / 284.8 / 294.7 / 294.9 | 4,121 | 406 | 82 |
| [5](slot5.json) | AMD EPYC 9V45 96-Core Processor | 73.099 | 72.264 | 11.918 | 10.449 | 284.5 / 284.4 / 294.9 / 294.3 | 4,121 | 406 | 82 |
| [6](slot6.json) | Intel(R) Xeon(R) 6975P-C | 90.811 | 92.387 | 14.261 | 12.607 | 284.4 / 284.2 / 294.9 / 294.5 | 4,121 | 406 | 82 |
| [7](slot7.json) | AMD EPYC 7763 64-Core Processor | 149.670 | 148.056 | 23.192 | 19.024 | 284.7 / 284.5 / 292.2 / 294.3 | 4,121 | 400 | 82 |

## Scaling on synthetic data

[Streamed revision](https://github.com/BowangLan/rastropy/tree/1716b5904880e9dd22aab68f92c74443a69f475d) ·
[Four hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50250457968) ·
[Construction and controls](SCALING.md)

Each job repeats six measured bins. Each comparison starts with the same
packed response. Scalar already uses Rastropy's single-trial Rust kernel.
This experiment excludes model setup and solving. Each row uses six
paired rounds after a warmup. Ratios remain visible for noisy controls.

### Elapsed milliseconds

| Spectra × bins | Scalar | Repeat | Grid | Scalar / grid | Scalar / repeat | Verdict | Peak MiB |
|---|---:|---:|---:|---|---|---|---:|
| [4 × 6](scale-crab.json) | 44.138 | 44.056 | 1.605 | 27.498× [26.406, 28.167] | 1.004× [0.997, 1.021] | Faster | 216.6 |
| [32 × 128](scale-medium.json) | 259.663 | 259.820 | 42.847 | 6.062× [6.028, 6.087] | 1.001× [0.998, 1.004] | Faster | 239.6 |
| [256 × 128](scale-large.json) | 1,841.773 | 1,832.559 | 240.856 | 7.634× [7.444, 7.759] | 0.994× [0.978, 1.021] | Faster | 241.9 |
| [1,024 × 1,024](scale-super.json) | 9,922.079 | 9,953.103 | 3,151.269 | 3.148× [3.103, 3.178] | 0.998× [0.995, 1.008] | Faster | 270.4 |

### Process CPU milliseconds

| Spectra × bins | Scalar | Repeat | Grid | Scalar / grid | Scalar / repeat | Verdict | Peak MiB |
|---|---:|---:|---:|---|---|---|---:|
| [4 × 6](scale-crab.json) | 44.136 | 44.058 | 1.607 | 27.466× [26.378, 28.129] | 1.004× [0.997, 1.021] | Faster | 216.6 |
| [32 × 128](scale-medium.json) | 259.662 | 259.809 | 42.851 | 6.061× [6.028, 6.086] | 1.001× [0.999, 1.004] | Faster | 239.6 |
| [256 × 128](scale-large.json) | 1,841.565 | 1,832.360 | 240.095 | 7.677× [7.473, 7.759] | 0.994× [0.979, 1.021] | Faster | 241.9 |
| [1,024 × 1,024](scale-super.json) | 9,919.306 | 9,952.321 | 3,151.016 | 3.148× [3.103, 3.177] | 0.998× [0.995, 1.008] | Faster | 270.4 |
