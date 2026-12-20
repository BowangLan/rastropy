# Reading unsigned pixels with fits.getdata · Second machine

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/a339ff9b4547a8161d901b353965a726bde5d6d6) · [Hosted comparison](REPORT.md)

Compare **Astropy** to **Rastropy · unsigned** for the effect of
`accelerate_fits_getdata(unsigned=True)`. Two controls show the
general `accelerate_fits()` and the default `accelerate_fits_getdata()`.
The default delegates scaled planes. Every method performs the same
image calls. M13 and bias exports include the file write and close.
The mixed JWST job also returns 60 mapped arrays whose pixel access
can be deferred.

Host · AMD EPYC Processor (with IBPB) · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

This development machine also ran builds and tests on other logical
CPUs. They can share processor and memory resources with the benchmark.
An interruption during the six-bias export left 12 complete tasks.
We retained them, checked the inputs again and restarted the unfinished
export from warm-up with the same wheel and schedule. We excluded the
15 completed rounds from the interrupted attempt. The last three tasks
ran after the export. Each result below uses one complete 48-round run.
We keep the two machines separate.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the four approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Read · M13 · read five images · 5 files · 5 planes

[Raw visits](second/m13.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 21.440 | 21.469 | 1.002× [0.971467, 1.041695] |
| Rastropy · general FITS | 18.682 | 17.715 | 1.059× [1.009528, 1.074573] |
| Rastropy · getdata default | 23.409 | 23.128 | 0.997× [0.976066, 1.041811] |
| Rastropy · unsigned | 11.901 | 11.935 | 0.976× [0.940140, 1.015294] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | 0.917× [0.895668, 0.953274] | Slower | No |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 21.438 | 21.471 | 59.059 | 58.742 |
| Rastropy · general FITS | 18.647 | 17.726 | 84.602 | 84.668 |
| Rastropy · getdata default | 23.413 | 23.129 | 84.969 | 84.887 |
| Rastropy · unsigned | 11.882 | 11.946 | 85.039 | 84.949 |

## Read · M13 · disable mapping · 5 files · 5 planes

[Raw visits](second/m13_copy.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 21.845 | 21.313 | 1.019× [0.993132, 1.045262] |
| Rastropy · general FITS | 18.052 | 17.906 | 1.009× [0.975244, 1.048993] |
| Rastropy · getdata default | 22.265 | 22.270 | 1.001× [0.979573, 1.030612] |
| Rastropy · unsigned | 12.190 | 12.130 | 1.000× [0.979105, 1.020314] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.209× [1.163332, 1.238149] | Faster | No |
| Astropy | Rastropy · getdata default | 0.977× [0.959660, 0.995793] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.790× [1.724029, 1.843249] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.804× [0.793655, 0.831709] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.491× [1.424303, 1.541477] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.816× [1.783710, 1.868321] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 21.856 | 21.346 | 58.762 | 58.891 |
| Rastropy · general FITS | 18.050 | 17.916 | 81.754 | 81.961 |
| Rastropy · getdata default | 22.274 | 22.233 | 84.863 | 85.059 |
| Rastropy · unsigned | 12.200 | 12.125 | 82.121 | 82.125 |

## Read · M13 · include headers · 5 files · 5 planes

[Raw visits](second/m13_headers.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 21.770 | 21.745 | 0.997× [0.970318, 1.023776] |
| Rastropy · general FITS | 18.482 | 18.046 | 1.022× [0.980932, 1.066351] |
| Rastropy · getdata default | 23.218 | 23.378 | 1.010× [0.972418, 1.044132] |
| Rastropy · unsigned | 12.993 | 12.083 | 1.058× [1.008486, 1.118009] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | 0.930× [0.888829, 0.963588] | Slower | No |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 21.772 | 21.749 | 58.777 | 58.742 |
| Rastropy · general FITS | 18.486 | 18.056 | 84.742 | 85.254 |
| Rastropy · getdata default | 23.207 | 23.389 | 84.797 | 85.062 |
| Rastropy · unsigned | 13.003 | 12.094 | 84.965 | 84.898 |

## Write sum · M13 · sum and save · 5 files · 5 planes

[Raw visits](second/stack.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 95.076 | 94.599 | 1.030× [0.939527, 1.081830] |
| Rastropy · general FITS | 89.678 | 85.959 | 1.008× [0.928820, 1.044323] |
| Rastropy · getdata default | 96.048 | 101.407 | 0.985× [0.898510, 1.057167] |
| Rastropy · unsigned | 85.719 | 80.540 | 1.009× [0.961821, 1.049098] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 95.059 | 94.595 | 67.441 | 67.211 |
| Rastropy · general FITS | 89.641 | 85.939 | 93.055 | 92.984 |
| Rastropy · getdata default | 95.989 | 101.411 | 93.391 | 93.246 |
| Rastropy · unsigned | 85.699 | 80.465 | 93.145 | 93.203 |

## Read · JWST · read 15 DQ arrays · 15 files · 15 planes

[Raw visits](second/jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 82.250 | 87.002 | 0.956× [0.872530, 1.036458] |
| Rastropy · general FITS | 72.901 | 72.959 | 0.965× [0.875419, 1.061167] |
| Rastropy · getdata default | 96.297 | 90.460 | 1.038× [0.908092, 1.142563] |
| Rastropy · unsigned | 11.713 | 12.059 | 1.023× [0.898124, 1.128055] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 82.025 | 86.960 | 54.820 | 54.523 |
| Rastropy · general FITS | 72.352 | 72.946 | 80.395 | 80.445 |
| Rastropy · getdata default | 96.310 | 90.473 | 80.387 | 80.422 |
| Rastropy · unsigned | 11.723 | 12.068 | 80.297 | 80.297 |

## Read · JWST · disable mapping · 15 files · 15 planes

[Raw visits](second/jwst_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 79.245 | 78.272 | 1.027× [0.934516, 1.123002] |
| Rastropy · general FITS | 65.558 | 75.363 | 0.950× [0.841504, 1.080486] |
| Rastropy · getdata default | 96.824 | 82.567 | 1.178× [1.123293, 1.309506] |
| Rastropy · unsigned | 11.072 | 10.345 | 1.014× [0.864559, 1.108702] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 79.228 | 78.267 | 54.645 | 54.512 |
| Rastropy · general FITS | 65.578 | 75.352 | 80.211 | 80.414 |
| Rastropy · getdata default | 96.820 | 82.579 | 80.422 | 80.277 |
| Rastropy · unsigned | 11.083 | 10.102 | 80.277 | 80.523 |

## Read · JWST · include headers · 15 files · 15 planes

[Raw visits](second/jwst_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 88.490 | 86.804 | 1.065× [0.968549, 1.151551] |
| Rastropy · general FITS | 78.054 | 72.064 | 1.007× [0.882040, 1.180101] |
| Rastropy · getdata default | 95.044 | 95.935 | 0.919× [0.804373, 1.112538] |
| Rastropy · unsigned | 12.305 | 12.283 | 0.985× [0.856595, 1.145832] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 88.447 | 85.454 | 54.680 | 54.543 |
| Rastropy · general FITS | 77.575 | 70.860 | 80.465 | 80.871 |
| Rastropy · getdata default | 94.968 | 95.931 | 81.012 | 80.520 |
| Rastropy · unsigned | 12.314 | 12.293 | 80.512 | 80.391 |

## Count · JWST · count bad pixels · 15 files · 15 planes

[Raw visits](second/flags.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 92.160 | 92.918 | 0.983× [0.896930, 1.111283] |
| Rastropy · general FITS | 89.445 | 86.454 | 1.057× [0.941425, 1.160935] |
| Rastropy · getdata default | 104.595 | 105.651 | 0.957× [0.856989, 1.011439] |
| Rastropy · unsigned | 13.494 | 14.114 | 0.953× [0.826829, 1.124708] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 91.010 | 92.928 | 54.816 | 54.512 |
| Rastropy · general FITS | 88.350 | 84.973 | 80.395 | 80.445 |
| Rastropy · getdata default | 103.793 | 105.362 | 79.758 | 80.297 |
| Rastropy · unsigned | 13.308 | 14.092 | 80.414 | 80.289 |

## Five planes · JWST · read all five planes · 15 files · 75 planes

[Raw visits](second/jwst_five.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 419.149 | 422.158 | 0.969× [0.877021, 1.035575] |
| Rastropy · general FITS | 383.619 | 366.379 | 1.049× [0.953301, 1.222359] |
| Rastropy · getdata default | 131.702 | 128.536 | 1.032× [0.952304, 1.163880] |
| Rastropy · unsigned | 34.691 | 32.574 | 0.987× [0.878753, 1.077024] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 415.041 | 414.666 | 83.934 | 83.926 |
| Rastropy · general FITS | 380.766 | 365.578 | 109.043 | 109.117 |
| Rastropy · getdata default | 131.347 | 127.800 | 109.473 | 108.645 |
| Rastropy · unsigned | 33.826 | 32.313 | 109.289 | 109.133 |

## Read · Palomar · VV124 · 1 file · 1 plane

[Raw visits](second/vv124.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 21.498 | 21.994 | 0.940× [0.874004, 1.090077] |
| Rastropy · general FITS | 16.924 | 16.621 | 1.015× [0.961598, 1.157365] |
| Rastropy · getdata default | 21.409 | 21.794 | 0.958× [0.865492, 1.031552] |
| Rastropy · unsigned | 14.553 | 14.087 | 1.007× [0.973075, 1.100810] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 21.329 | 21.806 | 75.184 | 75.059 |
| Rastropy · general FITS | 16.722 | 16.625 | 100.898 | 100.750 |
| Rastropy · getdata default | 21.316 | 21.765 | 101.105 | 100.969 |
| Rastropy · unsigned | 14.564 | 14.019 | 101.090 | 101.293 |

## Read · Palomar · read six biases · 6 files · 6 planes

[Raw visits](second/bias6.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 155.771 | 154.457 | 0.963× [0.896356, 1.053538] |
| Rastropy · general FITS | 128.707 | 125.558 | 1.104× [0.933222, 1.243827] |
| Rastropy · getdata default | 160.271 | 172.171 | 0.998× [0.933965, 1.037920] |
| Rastropy · unsigned | 107.646 | 115.491 | 0.982× [0.905071, 1.035423] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 155.470 | 154.090 | 157.070 | 156.902 |
| Rastropy · general FITS | 126.987 | 123.861 | 182.832 | 182.805 |
| Rastropy · getdata default | 157.249 | 172.000 | 183.020 | 182.715 |
| Rastropy · unsigned | 107.598 | 115.104 | 182.945 | 182.293 |

## Read · Palomar · disable mapping · 6 files · 6 planes

[Raw visits](second/bias6_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 160.751 | 157.791 | 0.985× [0.913150, 1.075066] |
| Rastropy · general FITS | 117.025 | 117.575 | 0.990× [0.923069, 1.069934] |
| Rastropy · getdata default | 173.066 | 161.069 | 1.032× [0.987662, 1.113540] |
| Rastropy · unsigned | 107.535 | 108.612 | 0.975× [0.932687, 1.043039] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 160.739 | 157.779 | 156.906 | 156.789 |
| Rastropy · general FITS | 117.038 | 117.499 | 166.148 | 166.793 |
| Rastropy · getdata default | 170.595 | 160.310 | 183.324 | 182.812 |
| Rastropy · unsigned | 107.550 | 108.615 | 166.496 | 165.832 |

## Write mean · Palomar · mean and save · 6 files · 6 planes

[Raw visits](second/mean6.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 480.826 | 496.818 | 0.976× [0.910776, 1.053814] |
| Rastropy · general FITS | 458.331 | 463.038 | 1.021× [0.946873, 1.061089] |
| Rastropy · getdata default | 495.485 | 507.544 | 0.982× [0.923043, 1.059056] |
| Rastropy · unsigned | 438.944 | 442.436 | 1.006× [0.932098, 1.111219] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 471.072 | 492.230 | 157.070 | 157.059 |
| Rastropy · general FITS | 453.807 | 457.826 | 182.824 | 182.922 |
| Rastropy · getdata default | 491.712 | 505.575 | 183.469 | 183.004 |
| Rastropy · unsigned | 438.610 | 438.344 | 183.043 | 183.129 |

## Read · Palomar · read 24 frames · 24 files · 24 planes

[Raw visits](second/all24.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 1,448.500 | 1,351.070 | 1.057× [1.001149, 1.106743] |
| Rastropy · general FITS | 1,237.190 | 1,276.172 | 0.940× [0.800958, 1.015314] |
| Rastropy · getdata default | 1,539.997 | 1,482.579 | 0.983× [0.947606, 1.095696] |
| Rastropy · unsigned | 1,246.780 | 1,301.982 | 1.018× [0.926415, 1.144044] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 1,434.840 | 1,340.829 | 451.465 | 451.477 |
| Rastropy · general FITS | 1,167.879 | 1,197.907 | 477.207 | 477.152 |
| Rastropy · getdata default | 1,473.323 | 1,395.948 | 477.828 | 477.301 |
| Rastropy · unsigned | 1,194.872 | 1,253.491 | 476.680 | 477.418 |

## Read · Palomar · 24 without mapping · 24 files · 24 planes

[Raw visits](second/all24_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 907.300 | 856.329 | 1.024× [0.982641, 1.062533] |
| Rastropy · general FITS | 681.406 | 715.974 | 0.923× [0.880317, 1.027946] |
| Rastropy · getdata default | 978.580 | 915.855 | 1.053× [0.954122, 1.127908] |
| Rastropy · unsigned | 629.839 | 629.691 | 0.993× [0.953981, 1.058235] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 906.682 | 855.699 | 451.258 | 451.398 |
| Rastropy · general FITS | 681.179 | 715.776 | 460.617 | 460.793 |
| Rastropy · getdata default | 978.351 | 909.659 | 475.633 | 466.953 |
| Rastropy · unsigned | 629.539 | 629.504 | 449.441 | 449.418 |

## Inspect · Palomar · inspect levels · 24 files · 24 planes

[Raw visits](second/qc24.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 780.965 | 762.464 | 1.046× [1.001886, 1.089547] |
| Rastropy · general FITS | 669.178 | 667.419 | 0.978× [0.961706, 1.029805] |
| Rastropy · getdata default | 820.637 | 812.823 | 1.007× [0.932385, 1.063073] |
| Rastropy · unsigned | 638.933 | 619.221 | 1.000× [0.937649, 1.052648] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | Withheld | Unstable | — |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 780.809 | 762.310 | 91.219 | 91.305 |
| Rastropy · general FITS | 665.874 | 658.132 | 116.652 | 116.984 |
| Rastropy · getdata default | 811.140 | 812.301 | 117.410 | 116.254 |
| Rastropy · unsigned | 632.043 | 613.316 | 117.117 | 117.184 |

[Binary and record identifiers](second/pins.json) · [Verification](verify.py)
· [Examples](../../../examples/unsigned_fits.py)

The files are warm and local. All approaches select the same extensions
in the same order. Each exported file or returned collection matches
the pinned [reference](reference.json). These results add no vote
to the [project comparison](../../workflow-timings.md).
