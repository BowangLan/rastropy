# How long does it take to read FITS images?

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/6f02c621f646d20d7920876dedd02d71e6ad3501) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50621762339)

Compare the same `fits.getdata` calls on the same files. **Astropy**
uses the original reader. **General FITS** runs `accelerate_fits()`,
including Rust card splitting and unsigned M13 conversion. **Getdata**
uses `accelerate_fits_getdata()` for direct image lookup and delegates
the two M13 tasks to Astropy. Timings for mapped images stop at array
return. Copy, count, cutout, conversion and sum tasks access pixels
inside the timed call. The two exports include writing and closing.

Host · INTEL(R) XEON(R) PLATINUM 8573C · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the three approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Map · Horsehead · primary image · 1 file · 1 call

[Raw visits](horse.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 0.961 | 0.951 | 1.009× [1.002775, 1.015452] |
| Rastropy · general FITS | 1.124 | 1.112 | 1.014× [1.005712, 1.020397] |
| Rastropy · getdata | 0.291 | 0.287 | 1.010× [1.005515, 1.023207] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 3.314× [3.254256, 3.348171] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.854× [0.848626, 0.859131] | Slower | No |
| Rastropy · general FITS | Rastropy · getdata | 3.858× [3.828521, 3.914404] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 0.962 | 0.952 | 62.227 | 62.113 |
| Rastropy · general FITS | 1.126 | 1.111 | 88.750 | 89.512 |
| Rastropy · getdata | 0.292 | 0.289 | 90.055 | 90.316 |

## Map · Hubble · default · 2 files · 2 calls

[Raw visits](hst.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 9.627 | 9.538 | 1.009× [1.004699, 1.013112] |
| Rastropy · general FITS | 9.860 | 9.815 | 1.005× [1.001310, 1.008866] |
| Rastropy · getdata | 0.867 | 0.863 | 1.006× [0.999398, 1.010878] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 11.131× [11.087311, 11.167037] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.979× [0.973264, 0.980393] | Inconclusive | No |
| Rastropy · general FITS | Rastropy · getdata | 11.361× [11.308967, 11.414275] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 9.630 | 9.542 | 89.004 | 88.109 |
| Rastropy · general FITS | 9.862 | 9.819 | 115.172 | 115.793 |
| Rastropy · getdata | 0.870 | 0.866 | 115.836 | 116.141 |

## Map · Hubble · ext=1 · 2 files · 2 calls

[Raw visits](hst_first.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 2.976 | 2.913 | 1.020× [1.013816, 1.030369] |
| Rastropy · general FITS | 2.949 | 2.984 | 0.984× [0.979972, 0.996113] |
| Rastropy · getdata | 0.580 | 0.585 | 1.001× [0.990074, 1.015317] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 5.130× [5.085061, 5.178688] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.011× [1.000737, 1.020353] | Inconclusive | No |
| Rastropy · general FITS | Rastropy · getdata | 5.084× [5.052754, 5.120631] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 2.979 | 2.916 | 89.039 | 88.109 |
| Rastropy · general FITS | 2.953 | 2.988 | 115.832 | 116.406 |
| Rastropy · getdata | 0.582 | 0.587 | 116.418 | 116.355 |

## Map · ACS/WFC · both chips · 1 file · 2 calls

[Raw visits](chips.json) · 2 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 4.001 | 4.011 | 0.995× [0.989518, 0.999744] |
| Rastropy · general FITS | 3.967 | 3.893 | 1.020× [1.014318, 1.022305] |
| Rastropy · getdata | 0.639 | 0.646 | 0.992× [0.983790, 1.000364] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 6.242× [6.185431, 6.317270] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.008× [0.999344, 1.014731] | Inconclusive | No |
| Rastropy · general FITS | Rastropy · getdata | 6.203× [6.162489, 6.270482] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 4.005 | 4.015 | 117.141 | 116.078 |
| Rastropy · general FITS | 3.971 | 3.897 | 143.105 | 144.383 |
| Rastropy · getdata | 0.642 | 0.648 | 144.367 | 144.477 |

## Map · JWST · default · 15 files · 15 calls

[Raw visits](jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 35.265 | 35.540 | 0.993× [0.990387, 0.994401] |
| Rastropy · general FITS | 33.563 | 33.311 | 1.006× [1.002137, 1.014625] |
| Rastropy · getdata | 2.483 | 2.463 | 1.008× [1.003258, 1.011918] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 14.181× [14.132192, 14.268735] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.051× [1.048255, 1.054282] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata | 13.548× [13.464473, 13.627515] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 35.270 | 35.544 | 63.133 | 62.102 |
| Rastropy · general FITS | 33.565 | 33.310 | 89.289 | 89.375 |
| Rastropy · getdata | 2.483 | 2.467 | 90.125 | 89.656 |

## Map · JWST · ext=1 · 15 files · 15 calls

[Raw visits](jwst_first.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 16.712 | 16.962 | 0.984× [0.982180, 0.988422] |
| Rastropy · general FITS | 13.986 | 13.805 | 1.013× [1.007042, 1.016183] |
| Rastropy · getdata | 1.588 | 1.578 | 1.008× [1.001856, 1.015870] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 10.500× [10.422618, 10.590270] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.195× [1.190922, 1.197969] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata | 8.778× [8.692299, 8.858367] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 16.717 | 16.966 | 61.715 | 63.055 |
| Rastropy · general FITS | 13.991 | 13.810 | 89.332 | 89.484 |
| Rastropy · getdata | 1.591 | 1.580 | 88.938 | 88.840 |

## Map · JWST · image and header · 15 files · 15 calls

[Raw visits](jwst_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 19.386 | 19.046 | 1.021× [1.013733, 1.028507] |
| Rastropy · general FITS | 15.394 | 15.618 | 0.989× [0.984106, 0.993023] |
| Rastropy · getdata | 2.585 | 2.601 | 0.996× [0.987636, 1.000661] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 7.493× [7.465367, 7.518856] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.264× [1.257504, 1.269878] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata | 5.952× [5.895751, 5.971791] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 19.388 | 19.051 | 61.730 | 62.105 |
| Rastropy · general FITS | 15.399 | 15.623 | 90.289 | 90.207 |
| Rastropy · getdata | 2.589 | 2.605 | 88.922 | 89.523 |

## Map · TESS · default · 10 files · 10 calls

[Raw visits](tess.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 11.365 | 11.312 | 1.004× [0.997139, 1.008949] |
| Rastropy · general FITS | 12.394 | 12.442 | 0.994× [0.989839, 0.998751] |
| Rastropy · getdata | 1.315 | 1.338 | 0.986× [0.976509, 0.996571] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 8.652× [8.589028, 8.703218] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.918× [0.909541, 0.923604] | Slower | No |
| Rastropy · general FITS | Rastropy · getdata | 9.429× [9.368587, 9.475149] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 11.370 | 11.317 | 222.113 | 223.051 |
| Rastropy · general FITS | 12.399 | 12.446 | 249.645 | 250.293 |
| Rastropy · getdata | 1.319 | 1.341 | 249.676 | 250.352 |

## Map · TESS · ext=1 · 10 files · 10 calls

[Raw visits](tess_first.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 7.821 | 7.855 | 0.998× [0.992441, 1.003116] |
| Rastropy · general FITS | 8.364 | 8.483 | 0.985× [0.980415, 0.989279] |
| Rastropy · getdata | 1.140 | 1.137 | 1.000× [0.991697, 1.013305] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 6.884× [6.847590, 6.943691] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.933× [0.930285, 0.938869] | Slower | No |
| Rastropy · general FITS | Rastropy · getdata | 7.332× [7.285034, 7.376337] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 7.826 | 7.860 | 221.652 | 222.031 |
| Rastropy · general FITS | 8.369 | 8.487 | 249.543 | 249.320 |
| Rastropy · getdata | 1.143 | 1.140 | 248.941 | 249.555 |

## Map · TESS · image and header · 10 files · 10 calls

[Raw visits](tess_headers.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 12.435 | 12.494 | 0.996× [0.989146, 0.997219] |
| Rastropy · general FITS | 10.829 | 10.924 | 0.990× [0.983775, 0.995356] |
| Rastropy · getdata | 2.944 | 2.948 | 0.999× [0.991669, 1.007782] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 4.231× [4.203918, 4.253393] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.149× [1.143239, 1.154771] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata | 3.680× [3.646179, 3.696583] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 12.436 | 12.499 | 221.730 | 222.922 |
| Rastropy · general FITS | 10.834 | 10.929 | 249.750 | 250.223 |
| Rastropy · getdata | 2.949 | 2.953 | 249.652 | 249.773 |

## Copy · TESS · read all pixels · 10 files · 10 calls

[Raw visits](tess_copy.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 63.681 | 63.505 | 1.000× [0.993213, 1.008540] |
| Rastropy · general FITS | 64.374 | 65.021 | 0.990× [0.982388, 0.997822] |
| Rastropy · getdata | 54.708 | 54.697 | 0.999× [0.994620, 1.010462] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 1.163× [1.153623, 1.172400] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.990× [0.983531, 0.999412] | Inconclusive | No |
| Rastropy · general FITS | Rastropy · getdata | 1.177× [1.164848, 1.183192] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 63.687 | 63.509 | 221.312 | 222.145 |
| Rastropy · general FITS | 64.380 | 64.992 | 248.934 | 248.984 |
| Rastropy · getdata | 54.714 | 54.702 | 249.656 | 249.676 |

## Count · Hubble · count quality flags · 2 files · 2 calls

[Raw visits](flags.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 11.161 | 11.177 | 1.004× [0.995767, 1.006640] |
| Rastropy · general FITS | 11.308 | 11.261 | 1.005× [0.999865, 1.009905] |
| Rastropy · getdata | 7.724 | 7.811 | 0.990× [0.986133, 0.995226] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 1.446× [1.436010, 1.452617] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.988× [0.984091, 0.991077] | Inconclusive | No |
| Rastropy · general FITS | Rastropy · getdata | 1.464× [1.459224, 1.469253] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 11.165 | 11.185 | 87.000 | 87.031 |
| Rastropy · general FITS | 11.314 | 11.266 | 111.613 | 111.676 |
| Rastropy · getdata | 7.729 | 7.816 | 112.414 | 111.797 |

## Cut out · TESS · write a cutout cube · 10 files · 10 calls

[Raw visits](crop.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 9.491 | 9.439 | 1.007× [1.002777, 1.010082] |
| Rastropy · general FITS | 9.967 | 9.976 | 0.999× [0.992704, 1.002868] |
| Rastropy · getdata | 2.962 | 2.965 | 0.996× [0.990701, 1.001804] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 3.203× [3.187194, 3.226809] | Faster | No |
| Astropy · fits.getdata | Rastropy · general FITS | 0.954× [0.949255, 0.958885] | Inconclusive | No |
| Rastropy · general FITS | Rastropy · getdata | 3.357× [3.327922, 3.382108] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 9.493 | 9.444 | 63.055 | 63.125 |
| Rastropy · general FITS | 9.971 | 9.981 | 88.738 | 89.371 |
| Rastropy · getdata | 2.966 | 2.969 | 89.539 | 89.359 |

## Convert · M13 · five scaled images · 5 files · 5 calls

[Raw visits](m13.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 12.035 | 12.393 | 0.968× [0.965329, 0.972952] |
| Rastropy · general FITS | 8.266 | 8.267 | 1.002× [0.998532, 1.008579] |
| Rastropy · getdata | 12.654 | 12.729 | 0.996× [0.992266, 1.000373] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 0.949× [0.944565, 0.952840] | Slower | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.455× [1.449386, 1.459177] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata | 0.652× [0.649912, 0.654964] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 12.039 | 12.397 | 70.527 | 69.492 |
| Rastropy · general FITS | 8.271 | 8.267 | 94.406 | 94.941 |
| Rastropy · getdata | 12.659 | 12.734 | 94.285 | 94.945 |

## Add · M13 · add and write · 5 files · 5 calls

[Raw visits](stack.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.getdata | 31.391 | 32.119 | 0.978× [0.972223, 0.990915] |
| Rastropy · general FITS | 29.256 | 29.742 | 0.987× [0.978908, 0.997409] |
| Rastropy · getdata | 32.467 | 33.144 | 0.979× [0.970037, 0.987430] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.getdata | Rastropy · getdata | 0.968× [0.957927, 0.976641] | Inconclusive | No |
| Astropy · fits.getdata | Rastropy · general FITS | 1.072× [1.066717, 1.082342] | Faster | No |
| Rastropy · general FITS | Rastropy · getdata | 0.902× [0.894465, 0.909393] | Slower | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.getdata | 31.397 | 32.109 | 77.902 | 78.859 |
| Rastropy · general FITS | 29.262 | 29.743 | 102.559 | 102.672 |
| Rastropy · getdata | 32.467 | 33.144 | 102.508 | 103.137 |

[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Example](../../../examples/fits_image_reads.py)

The files are warm and local. Omitted extension and `ext=1` can visit
different numbers of HDUs. Every ratio compares the same arguments.
These results add no vote to the
[project comparison](../../workflow-timings.md).
