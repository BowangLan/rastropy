# Choosing JWST exposures by FITS keyword

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/3467566e4a5d29b35a6be057c0caac86cad40c67) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50609929971)

All three tasks use the same 15 local NIRSpec rate files. Each row
measures the complete task on all files. Read each group separately.
Astropy **getval** and Rastropy **reread** reopen the file on every
request. Astropy **read once** keeps each full header for that task.
Rastropy **fixed** reuses the validated primary headers. The latter two
require unchanged files throughout the task. Each task starts fresh.

Host · Intel(R) Xeon(R) 6975P-C · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the four approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Read the detector · 15 keyword requests

[Raw visits](detector.json) · 8 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getval | 8.467 | 8.632 | 0.980× [0.978136, 0.983136] |
| Astropy · read once | 8.604 | 8.485 | 1.014× [1.013274, 1.015496] |
| Rastropy · reread | 0.300 | 0.304 | 0.988× [0.980363, 0.994113] |
| Rastropy · fixed | 0.318 | 0.316 | 1.006× [1.000898, 1.010919] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getval | Rastropy · reread | 28.150× [28.052118, 28.276717] | Faster | No |
| Astropy · getval | Rastropy · fixed | 26.633× [26.597136, 26.686080] | Faster | No |
| Astropy · getval | Astropy · read once | 0.984× [0.982637, 0.985363] | Inconclusive | No |
| Astropy · read once | Rastropy · reread | 28.594× [28.501593, 28.742204] | Faster | No |
| Astropy · read once | Rastropy · fixed | 27.092× [27.002146, 27.170761] | Faster | No |
| Rastropy · reread | Rastropy · fixed | 0.942× [0.938156, 0.946489] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getval | 8.469 | 8.633 | 65.648 | 64.656 |
| Astropy · read once | 8.605 | 8.486 | 64.688 | 64.652 |
| Rastropy · reread | 0.301 | 0.305 | 67.746 | 66.891 |
| Rastropy · fixed | 0.319 | 0.316 | 67.840 | 67.867 |

## Select one setting · 78 keyword requests

[Raw visits](select.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getval | 44.482 | 43.938 | 1.013× [1.010912, 1.014815] |
| Astropy · read once | 10.404 | 10.346 | 1.005× [1.001716, 1.010726] |
| Rastropy · reread | 0.808 | 0.809 | 0.997× [0.991067, 1.002559] |
| Rastropy · fixed | 0.629 | 0.627 | 0.998× [0.991057, 1.005189] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getval | Rastropy · reread | 55.129× [54.884343, 55.219309] | Faster | No |
| Astropy · getval | Rastropy · fixed | 70.982× [70.367386, 71.547168] | Faster | No |
| Astropy · getval | Astropy · read once | 4.288× [4.260212, 4.314039] | Faster | No |
| Astropy · read once | Rastropy · reread | 12.831× [12.785644, 12.933689] | Faster | No |
| Astropy · read once | Rastropy · fixed | 16.609× [16.451367, 16.737145] | Faster | No |
| Rastropy · reread | Rastropy · fixed | 1.285× [1.275468, 1.298124] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getval | 44.480 | 43.940 | 64.613 | 64.668 |
| Astropy · read once | 10.404 | 10.348 | 65.582 | 65.594 |
| Rastropy · reread | 0.810 | 0.811 | 67.863 | 67.859 |
| Rastropy · fixed | 0.630 | 0.628 | 67.816 | 66.898 |

## Group every exposure · 1,305 keyword requests

[Raw visits](groups.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getval | 727.153 | 737.051 | 0.986× [0.985573, 0.987361] |
| Astropy · read once | 14.734 | 14.743 | 1.000× [0.996449, 1.002694] |
| Rastropy · reread | 12.466 | 12.465 | 0.998× [0.996874, 1.000716] |
| Rastropy · fixed | 5.673 | 5.547 | 1.023× [1.018404, 1.025857] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getval | Rastropy · reread | 58.344× [58.247799, 58.431547] | Faster | No |
| Astropy · getval | Rastropy · fixed | 128.205× [128.046586, 128.502488] | Faster | Yes |
| Astropy · getval | Astropy · read once | 49.405× [49.282452, 49.595218] | Faster | No |
| Astropy · read once | Rastropy · reread | 1.183× [1.176675, 1.185117] | Faster | No |
| Astropy · read once | Rastropy · fixed | 2.593× [2.580996, 2.603506] | Faster | No |
| Rastropy · reread | Rastropy · fixed | 2.200× [2.193916, 2.204479] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getval | 727.103 | 737.006 | 65.625 | 65.449 |
| Astropy · read once | 14.735 | 14.743 | 64.621 | 65.539 |
| Rastropy · reread | 12.468 | 12.467 | 67.840 | 67.828 |
| Rastropy · fixed | 5.676 | 5.549 | 66.902 | 67.820 |

[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Example](../../../examples/jwst_exposure_groups.py)

The grouping task rescans the file list once per anchor. This design
compares ways to read the same keywords in existing code. Changing
the grouping algorithm could change the result. The times exclude
downloads and calibration. They add no vote to the
[project comparison](../../workflow-timings.md).
