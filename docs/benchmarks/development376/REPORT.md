# Reading unsigned pixels with fits.getdata · Hosted run

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/a339ff9b4547a8161d901b353965a726bde5d6d6) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50634414429/job/156240324681)

Compare **Astropy** to **Rastropy · unsigned** for the effect of
`accelerate_fits_getdata(unsigned=True)`. Two controls show the
general `accelerate_fits()` and the default `accelerate_fits_getdata()`.
The default delegates scaled planes. Every method performs the same
image calls. M13 and bias exports include the file write and close.
The mixed JWST job also returns 60 mapped arrays whose pixel access
can be deferred.

Host · AMD EPYC 9V74 80-Core Processor · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the four approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Read · M13 · read five images · 5 files · 5 planes

[Raw visits](m13.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 7.584 | 7.560 | 1.002× [0.999351, 1.006065] |
| Rastropy · general FITS | 6.628 | 6.616 | 1.002× [1.000182, 1.006890] |
| Rastropy · getdata default | 8.143 | 8.075 | 1.005× [1.001324, 1.009694] |
| Rastropy · unsigned | 4.714 | 4.748 | 0.994× [0.989211, 0.996211] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.144× [1.139720, 1.147723] | Faster | No |
| Astropy | Rastropy · getdata default | 0.934× [0.931328, 0.937546] | Slower | No |
| Astropy | Rastropy · unsigned | 1.606× [1.601647, 1.609225] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.817× [0.814316, 0.820066] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.406× [1.403154, 1.411947] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.718× [1.712608, 1.727561] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 7.587 | 7.564 | 70.613 | 70.191 |
| Rastropy · general FITS | 6.632 | 6.619 | 94.961 | 94.973 |
| Rastropy · getdata default | 8.144 | 8.079 | 95.379 | 95.445 |
| Rastropy · unsigned | 4.718 | 4.751 | 95.270 | 95.082 |

## Read · M13 · disable mapping · 5 files · 5 planes

[Raw visits](m13_copy.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 7.443 | 7.554 | 0.986× [0.979557, 0.987641] |
| Rastropy · general FITS | 6.656 | 6.616 | 1.005× [0.999778, 1.008884] |
| Rastropy · getdata default | 8.040 | 8.059 | 1.000× [0.994882, 1.002276] |
| Rastropy · unsigned | 4.770 | 4.795 | 0.996× [0.991697, 1.002051] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.120× [1.114951, 1.127410] | Faster | No |
| Astropy | Rastropy · getdata default | 0.925× [0.921665, 0.928544] | Slower | No |
| Astropy | Rastropy · unsigned | 1.557× [1.550504, 1.565641] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.824× [0.821617, 0.828723] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.390× [1.384285, 1.394122] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.683× [1.675732, 1.688534] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 7.446 | 7.551 | 70.250 | 69.305 |
| Rastropy · general FITS | 6.659 | 6.617 | 92.191 | 92.035 |
| Rastropy · getdata default | 8.039 | 8.062 | 95.059 | 95.324 |
| Rastropy · unsigned | 4.773 | 4.798 | 92.285 | 92.246 |

## Read · M13 · include headers · 5 files · 5 planes

[Raw visits](m13_headers.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 7.663 | 7.617 | 1.004× [1.001969, 1.009265] |
| Rastropy · general FITS | 6.677 | 6.702 | 0.998× [0.993200, 1.001265] |
| Rastropy · getdata default | 8.092 | 8.113 | 0.995× [0.990519, 1.000497] |
| Rastropy · unsigned | 4.921 | 4.921 | 1.000× [0.997074, 1.002510] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.149× [1.145350, 1.152435] | Faster | No |
| Astropy | Rastropy · getdata default | 0.948× [0.945377, 0.951173] | Slower | No |
| Astropy | Rastropy · unsigned | 1.561× [1.555169, 1.564923] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.826× [0.822888, 0.830037] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.357× [1.350828, 1.359644] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.645× [1.637518, 1.650839] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 7.668 | 7.620 | 69.559 | 70.535 |
| Rastropy · general FITS | 6.681 | 6.705 | 94.480 | 95.215 |
| Rastropy · getdata default | 8.096 | 8.114 | 95.430 | 95.449 |
| Rastropy · unsigned | 4.924 | 4.924 | 95.281 | 95.340 |

## Write sum · M13 · sum and save · 5 files · 5 planes

[Raw visits](stack.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 23.279 | 23.232 | 1.001× [0.997719, 1.004471] |
| Rastropy · general FITS | 22.402 | 22.371 | 1.001× [0.997675, 1.005122] |
| Rastropy · getdata default | 25.168 | 23.701 | 1.062× [1.058347, 1.065206] |
| Rastropy · unsigned | 20.413 | 19.110 | 1.068× [1.063299, 1.072252] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.037× [1.032891, 1.041497] | Inconclusive | No |
| Astropy | Rastropy · getdata default | Withheld | Unstable | — |
| Astropy | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · getdata default | Withheld | Unstable | — |
| Rastropy · general FITS | Rastropy · unsigned | Withheld | Unstable | — |
| Rastropy · getdata default | Rastropy · unsigned | Withheld | Unstable | — |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 23.283 | 23.236 | 77.980 | 78.500 |
| Rastropy · general FITS | 22.406 | 22.375 | 103.277 | 103.230 |
| Rastropy · getdata default | 25.165 | 23.705 | 103.496 | 102.961 |
| Rastropy · unsigned | 20.418 | 19.112 | 103.559 | 103.516 |

## Read · JWST · read 15 DQ arrays · 15 files · 15 planes

[Raw visits](jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 22.479 | 22.400 | 1.003× [1.001094, 1.006007] |
| Rastropy · general FITS | 19.056 | 19.032 | 1.001× [0.997044, 1.005025] |
| Rastropy · getdata default | 24.886 | 24.969 | 0.997× [0.993988, 0.999625] |
| Rastropy · unsigned | 3.639 | 3.664 | 0.995× [0.988938, 1.001060] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.178× [1.176376, 1.183233] | Faster | No |
| Astropy | Rastropy · getdata default | 0.903× [0.901163, 0.905616] | Slower | No |
| Astropy | Rastropy · unsigned | 6.174× [6.159908, 6.199249] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.765× [0.761712, 0.768133] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 5.229× [5.211098, 5.247674] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 6.834× [6.820327, 6.857602] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 22.482 | 22.402 | 64.480 | 65.152 |
| Rastropy · general FITS | 19.060 | 19.035 | 90.852 | 90.582 |
| Rastropy · getdata default | 24.889 | 24.973 | 90.660 | 90.844 |
| Rastropy · unsigned | 3.643 | 3.667 | 90.953 | 90.832 |

## Read · JWST · disable mapping · 15 files · 15 planes

[Raw visits](jwst_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 22.103 | 22.272 | 0.994× [0.990915, 0.996527] |
| Rastropy · general FITS | 18.306 | 18.410 | 0.994× [0.992036, 0.998152] |
| Rastropy · getdata default | 24.628 | 24.386 | 1.009× [1.006582, 1.011426] |
| Rastropy · unsigned | 3.517 | 3.524 | 0.999× [0.992361, 1.004903] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.206× [1.201606, 1.208609] | Faster | No |
| Astropy | Rastropy · getdata default | 0.898× [0.895233, 0.898992] | Slower | No |
| Astropy | Rastropy · unsigned | 6.293× [6.261970, 6.317631] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.744× [0.741584, 0.745595] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 5.205× [5.175165, 5.239742] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 7.004× [6.973247, 7.026983] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 22.107 | 22.276 | 64.066 | 64.176 |
| Rastropy · general FITS | 18.309 | 18.414 | 90.637 | 90.270 |
| Rastropy · getdata default | 24.632 | 24.388 | 90.762 | 90.793 |
| Rastropy · unsigned | 3.521 | 3.524 | 90.859 | 90.898 |

## Read · JWST · include headers · 15 files · 15 planes

[Raw visits](jwst_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 23.056 | 23.083 | 0.999× [0.995781, 1.001739] |
| Rastropy · general FITS | 19.511 | 19.383 | 1.008× [1.004762, 1.010620] |
| Rastropy · getdata default | 25.581 | 25.588 | 0.998× [0.994222, 1.001301] |
| Rastropy · unsigned | 3.998 | 3.969 | 1.006× [1.003018, 1.010016] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.181× [1.174507, 1.186257] | Faster | No |
| Astropy | Rastropy · getdata default | 0.903× [0.900793, 0.905080] | Slower | No |
| Astropy | Rastropy · unsigned | 5.791× [5.750622, 5.814639] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.766× [0.761176, 0.768151] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 4.899× [4.869415, 4.932430] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 6.411× [6.389905, 6.428766] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 23.059 | 23.087 | 65.457 | 65.418 |
| Rastropy · general FITS | 19.515 | 19.386 | 90.117 | 90.789 |
| Rastropy · getdata default | 25.584 | 25.591 | 90.973 | 90.777 |
| Rastropy · unsigned | 4.001 | 3.972 | 90.770 | 90.238 |

## Count · JWST · count bad pixels · 15 files · 15 planes

[Raw visits](flags.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 23.113 | 23.121 | 0.999× [0.996302, 1.001251] |
| Rastropy · general FITS | 19.664 | 19.544 | 1.006× [1.003060, 1.010426] |
| Rastropy · getdata default | 25.590 | 25.653 | 0.997× [0.995987, 1.000120] |
| Rastropy · unsigned | 4.165 | 4.184 | 0.993× [0.988473, 0.997096] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.171× [1.168991, 1.174806] | Faster | No |
| Astropy | Rastropy · getdata default | 0.903× [0.901089, 0.904360] | Slower | No |
| Astropy | Rastropy · unsigned | 5.544× [5.520541, 5.567942] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.769× [0.766664, 0.770847] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 4.715× [4.698391, 4.741578] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 6.151× [6.119184, 6.178937] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 23.116 | 23.124 | 65.406 | 64.113 |
| Rastropy · general FITS | 19.667 | 19.548 | 90.645 | 90.473 |
| Rastropy · getdata default | 25.589 | 25.657 | 90.559 | 90.688 |
| Rastropy · unsigned | 4.168 | 4.187 | 90.820 | 91.012 |

## Five planes · JWST · read all five planes · 15 files · 75 planes

[Raw visits](jwst_five.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 98.653 | 97.794 | 1.008× [1.004907, 1.009352] |
| Rastropy · general FITS | 81.705 | 81.342 | 1.006× [1.003674, 1.009465] |
| Rastropy · getdata default | 31.296 | 31.379 | 0.995× [0.993339, 0.999893] |
| Rastropy · unsigned | 8.809 | 8.788 | 1.004× [0.998900, 1.006516] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.207× [1.204516, 1.210449] | Faster | No |
| Astropy | Rastropy · getdata default | 3.155× [3.143784, 3.161779] | Faster | No |
| Astropy | Rastropy · unsigned | 11.208× [11.172988, 11.235352] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 2.614× [2.603971, 2.626139] | Faster | No |
| Rastropy · general FITS | Rastropy · unsigned | 9.285× [9.268941, 9.315067] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 3.556× [3.541097, 3.563361] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 98.656 | 97.797 | 93.992 | 95.070 |
| Rastropy · general FITS | 81.697 | 81.336 | 119.250 | 118.715 |
| Rastropy · getdata default | 31.296 | 31.375 | 119.340 | 119.320 |
| Rastropy · unsigned | 8.813 | 8.792 | 119.445 | 119.289 |

## Read · Palomar · VV124 · 1 file · 1 plane

[Raw visits](vv124.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 5.508 | 5.756 | 0.959× [0.950140, 0.961818] |
| Rastropy · general FITS | 4.304 | 4.309 | 1.000× [0.997121, 1.001629] |
| Rastropy · getdata default | 6.030 | 6.038 | 0.999× [0.993973, 1.006517] |
| Rastropy · unsigned | 3.675 | 3.675 | 1.001× [0.998840, 1.002641] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.280× [1.274319, 1.287764] | Faster | No |
| Astropy | Rastropy · getdata default | 0.910× [0.906005, 0.918495] | Slower | No |
| Astropy | Rastropy · unsigned | 1.502× [1.496002, 1.510450] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.714× [0.709727, 0.719328] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.171× [1.169130, 1.177089] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.640× [1.634165, 1.651869] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 5.513 | 5.760 | 86.715 | 86.332 |
| Rastropy · general FITS | 4.308 | 4.312 | 110.594 | 110.566 |
| Rastropy · getdata default | 6.035 | 6.042 | 111.492 | 111.484 |
| Rastropy · unsigned | 3.678 | 3.678 | 111.742 | 111.590 |

## Read · Palomar · read six biases · 6 files · 6 planes

[Raw visits](bias6.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 40.496 | 40.644 | 0.996× [0.994099, 0.999910] |
| Rastropy · general FITS | 32.023 | 32.107 | 0.998× [0.996406, 1.000187] |
| Rastropy · getdata default | 41.844 | 41.915 | 0.996× [0.994377, 0.998368] |
| Rastropy · unsigned | 28.836 | 28.141 | 1.025× [1.021478, 1.027926] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.264× [1.262003, 1.266956] | Faster | No |
| Astropy | Rastropy · getdata default | 0.969× [0.966691, 0.971424] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.404× [1.401495, 1.408636] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.766× [0.763755, 0.768039] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.111× [1.108065, 1.111488] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.450× [1.448188, 1.452812] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 40.501 | 40.649 | 167.660 | 168.254 |
| Rastropy · general FITS | 32.019 | 32.107 | 193.172 | 192.984 |
| Rastropy · getdata default | 41.838 | 41.917 | 193.340 | 193.230 |
| Rastropy · unsigned | 28.840 | 28.146 | 193.613 | 192.836 |

## Read · Palomar · disable mapping · 6 files · 6 planes

[Raw visits](bias6_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 47.076 | 47.275 | 0.996× [0.994692, 0.999236] |
| Rastropy · general FITS | 36.224 | 36.287 | 0.999× [0.996524, 1.000258] |
| Rastropy · getdata default | 49.015 | 48.768 | 1.004× [1.002702, 1.006262] |
| Rastropy · unsigned | 33.373 | 33.334 | 1.000× [0.995318, 1.002848] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.301× [1.297467, 1.303708] | Faster | No |
| Astropy | Rastropy · getdata default | 0.963× [0.960254, 0.964530] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.412× [1.409901, 1.414257] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.740× [0.737542, 0.741633] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.086× [1.083783, 1.088744] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.469× [1.466911, 1.472447] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 47.081 | 47.267 | 167.801 | 167.676 |
| Rastropy · general FITS | 36.219 | 36.286 | 176.727 | 175.840 |
| Rastropy · getdata default | 49.012 | 48.766 | 193.441 | 193.512 |
| Rastropy · unsigned | 33.377 | 33.339 | 176.785 | 176.859 |

## Write mean · Palomar · mean and save · 6 files · 6 planes

[Raw visits](mean6.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 87.380 | 88.277 | 0.992× [0.987116, 0.993534] |
| Rastropy · general FITS | 78.639 | 78.326 | 1.006× [1.002431, 1.007790] |
| Rastropy · getdata default | 88.788 | 87.977 | 1.008× [1.005444, 1.010341] |
| Rastropy · unsigned | 74.469 | 75.314 | 0.987× [0.985507, 0.990706] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.111× [1.106305, 1.112876] | Faster | No |
| Astropy | Rastropy · getdata default | 0.985× [0.981673, 0.987604] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.174× [1.170513, 1.176672] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.886× [0.884563, 0.888965] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.058× [1.055884, 1.059127] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.192× [1.190266, 1.195683] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 87.381 | 88.276 | 167.715 | 168.383 |
| Rastropy · general FITS | 78.638 | 78.314 | 192.863 | 192.906 |
| Rastropy · getdata default | 88.774 | 87.980 | 193.391 | 193.180 |
| Rastropy · unsigned | 74.469 | 75.313 | 193.348 | 192.750 |

## Read · Palomar · read 24 frames · 24 files · 24 planes

[Raw visits](all24.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 161.768 | 160.700 | 1.005× [1.003010, 1.009475] |
| Rastropy · general FITS | 125.154 | 125.255 | 1.000× [0.997917, 1.002093] |
| Rastropy · getdata default | 165.490 | 165.602 | 1.000× [0.998860, 1.002590] |
| Rastropy · unsigned | 113.076 | 113.000 | 1.002× [1.000550, 1.002690] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.291× [1.286844, 1.294248] | Faster | No |
| Astropy | Rastropy · getdata default | 0.977× [0.974398, 0.979536] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.430× [1.427444, 1.433761] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.756× [0.754927, 0.757758] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.107× [1.104487, 1.109660] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.465× [1.463429, 1.466807] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 161.765 | 160.677 | 462.637 | 463.051 |
| Rastropy · general FITS | 125.128 | 125.255 | 488.012 | 487.848 |
| Rastropy · getdata default | 165.436 | 165.592 | 488.066 | 488.277 |
| Rastropy · unsigned | 113.065 | 112.995 | 488.203 | 487.449 |

## Read · Palomar · 24 without mapping · 24 files · 24 planes

[Raw visits](all24_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 192.955 | 192.368 | 1.000× [0.997181, 1.005724] |
| Rastropy · general FITS | 147.637 | 148.381 | 0.998× [0.992430, 1.004169] |
| Rastropy · getdata default | 195.906 | 195.781 | 0.997× [0.991588, 1.003451] |
| Rastropy · unsigned | 135.502 | 135.841 | 0.996× [0.994558, 1.001383] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.304× [1.296655, 1.308335] | Faster | No |
| Astropy | Rastropy · getdata default | 0.987× [0.982416, 0.988817] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.424× [1.416466, 1.431797] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.757× [0.754036, 0.761292] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.092× [1.085459, 1.097253] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.447× [1.439766, 1.452190] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 192.804 | 192.357 | 463.453 | 463.371 |
| Rastropy · general FITS | 147.627 | 148.368 | 471.289 | 471.414 |
| Rastropy · getdata default | 195.892 | 195.770 | 488.375 | 488.031 |
| Rastropy · unsigned | 135.503 | 135.839 | 471.531 | 471.367 |

## Inspect · Palomar · inspect levels · 24 files · 24 planes

[Raw visits](qc24.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy | 212.188 | 210.993 | 1.007× [0.999994, 1.009252] |
| Rastropy · general FITS | 180.860 | 181.101 | 1.004× [0.999028, 1.009328] |
| Rastropy · getdata default | 217.285 | 217.200 | 1.006× [0.999455, 1.012316] |
| Rastropy · unsigned | 168.665 | 168.119 | 1.005× [1.000140, 1.009214] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy | Rastropy · general FITS | 1.169× [1.164808, 1.173253] | Faster | No |
| Astropy | Rastropy · getdata default | 0.975× [0.969932, 0.977409] | Inconclusive | No |
| Astropy | Rastropy · unsigned | 1.257× [1.250767, 1.264271] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata default | 0.835× [0.830439, 0.837862] | Slower | No |
| Rastropy · general FITS | Rastropy · unsigned | 1.077× [1.073911, 1.080302] | Faster | No |
| Rastropy · getdata default | Rastropy · unsigned | 1.290× [1.284980, 1.298551] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 212.165 | 210.975 | 103.078 | 102.855 |
| Rastropy · general FITS | 180.819 | 181.097 | 127.047 | 127.637 |
| Rastropy · getdata default | 217.287 | 217.183 | 127.750 | 127.945 |
| Rastropy · unsigned | 168.636 | 168.088 | 127.887 | 127.938 |

[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Examples](../../../examples/unsigned_fits.py)

The files are warm and local. All approaches select the same extensions
in the same order. Each exported file or returned collection matches
the pinned [reference](reference.json). These results add no vote
to the [project comparison](../../workflow-timings.md).
