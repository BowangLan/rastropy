# How long does it take to summarize FITS files?

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/48066e8d774297bb5fa2544373778aaea3d7aa64) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50617917579)

Each comparison uses the same `fits.info` calls on the same files.
**Astropy** opens the files and creates the HDUs. **Cards** adds Rust
card splitting. **Summary** reads the fields directly in Rust. Astropy
formats every report. Print tasks send text to an in-memory stream,
row tasks return typed lists and the final task creates a new text file.

Host · AMD EPYC 9V45 96-Core Processor · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the three approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## Print · Hubble COS · 10 files · 28 HDUs

[Raw visits](display_hst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 11.783 | 11.675 | 1.005× [1.001537, 1.010356] |
| Rastropy · cards | 9.299 | 9.255 | 1.005× [1.001139, 1.012149] |
| Rastropy · summary | 0.535 | 0.523 | 1.007× [0.997257, 1.025734] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 22.446× [22.147214, 22.675273] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.270× [1.261144, 1.280929] | Faster | No |
| Rastropy · cards | Rastropy · summary | 17.534× [17.400920, 17.839204] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 11.785 | 11.676 | 63.082 | 62.062 |
| Rastropy · cards | 9.301 | 9.258 | 90.352 | 90.445 |
| Rastropy · summary | 0.537 | 0.525 | 89.488 | 89.387 |

## Print · JWST NIRSpec · 15 files · 105 HDUs

[Raw visits](display_jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 24.813 | 24.840 | 0.995× [0.985584, 0.998902] |
| Rastropy · cards | 22.426 | 22.433 | 0.999× [0.993380, 1.002968] |
| Rastropy · summary | 1.099 | 1.092 | 1.007× [0.994075, 1.012683] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 22.569× [22.149513, 22.682441] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.105× [1.099349, 1.115462] | Faster | No |
| Rastropy · cards | Rastropy · summary | 20.264× [20.152147, 20.585883] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 24.816 | 24.843 | 63.008 | 63.129 |
| Rastropy · cards | 22.429 | 22.432 | 90.410 | 90.297 |
| Rastropy · summary | 1.102 | 1.095 | 89.348 | 89.488 |

## Print · Kepler-69 · 17 files · 51 HDUs

[Raw visits](display_kepler.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 19.837 | 20.009 | 0.992× [0.988211, 0.998118] |
| Rastropy · cards | 17.930 | 17.774 | 1.006× [0.998394, 1.009707] |
| Rastropy · summary | 0.718 | 0.724 | 0.984× [0.976159, 0.989010] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 27.610× [27.292194, 27.850807] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.112× [1.106108, 1.113892] | Faster | No |
| Rastropy · cards | Rastropy · summary | 24.926× [24.757177, 25.199136] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 19.840 | 20.011 | 63.070 | 62.945 |
| Rastropy · cards | 17.926 | 17.777 | 90.629 | 90.488 |
| Rastropy · summary | 0.720 | 0.726 | 90.363 | 90.199 |

## Print · TESS sector 1 · 10 files · 30 HDUs

[Raw visits](display_tess.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 12.319 | 12.423 | 0.993× [0.987122, 0.998637] |
| Rastropy · cards | 9.792 | 9.694 | 1.010× [1.002669, 1.017055] |
| Rastropy · summary | 0.534 | 0.538 | 0.997× [0.984444, 1.002964] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 23.012× [22.827908, 23.335883] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.261× [1.253414, 1.269347] | Faster | No |
| Rastropy · cards | Rastropy · summary | 18.313× [17.948966, 18.441688] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 12.321 | 12.425 | 62.156 | 62.059 |
| Rastropy · cards | 9.795 | 9.697 | 90.168 | 90.008 |
| Rastropy · summary | 0.537 | 0.540 | 89.664 | 89.559 |

## Print · Legacy Surveys DR9 · 2 files · 4 HDUs

[Raw visits](display_legacy.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 2.626 | 2.605 | 1.007× [0.999434, 1.010665] |
| Rastropy · cards | 2.539 | 2.534 | 0.999× [0.990214, 1.009726] |
| Rastropy · summary | 0.139 | 0.136 | 1.013× [1.006840, 1.027380] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 19.102× [18.587437, 19.341165] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.035× [1.029574, 1.044607] | Inconclusive | No |
| Rastropy · cards | Rastropy · summary | 18.269× [18.018162, 18.673197] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 2.627 | 2.607 | 62.172 | 62.125 |
| Rastropy · cards | 2.539 | 2.534 | 90.594 | 90.375 |
| Rastropy · summary | 0.140 | 0.138 | 90.371 | 90.109 |

## Print · SDSS DR16Q · 2 files · 4 HDUs

[Raw visits](display_sdss.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 3.362 | 3.371 | 0.988× [0.984438, 0.997715] |
| Rastropy · cards | 3.094 | 3.070 | 1.011× [1.007164, 1.015946] |
| Rastropy · summary | 0.141 | 0.141 | 0.998× [0.984234, 1.010264] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 23.671× [23.277000, 24.102636] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.078× [1.071132, 1.082388] | Faster | No |
| Rastropy · cards | Rastropy · summary | 21.940× [21.333092, 22.327323] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 3.363 | 3.373 | 63.070 | 62.109 |
| Rastropy · cards | 3.095 | 3.072 | 90.266 | 90.473 |
| Rastropy · summary | 0.142 | 0.143 | 89.805 | 89.633 |

## Return rows · Hubble COS · 10 files · 28 HDUs

[Raw visits](rows_hst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 11.811 | 11.853 | 0.992× [0.985711, 0.997243] |
| Rastropy · cards | 9.315 | 9.245 | 1.003× [0.993065, 1.013807] |
| Rastropy · summary | 0.513 | 0.516 | 0.998× [0.975154, 1.002764] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 22.888× [22.560785, 23.087967] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.265× [1.257248, 1.279556] | Faster | No |
| Rastropy · cards | Rastropy · summary | 18.130× [17.854191, 18.303844] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 11.813 | 11.855 | 63.109 | 62.133 |
| Rastropy · cards | 9.318 | 9.248 | 89.438 | 90.445 |
| Rastropy · summary | 0.515 | 0.518 | 90.047 | 89.973 |

## Return rows · JWST NIRSpec · 15 files · 105 HDUs

[Raw visits](rows_jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 25.159 | 24.909 | 1.012× [1.007809, 1.015875] |
| Rastropy · cards | 22.226 | 22.018 | 1.008× [1.003449, 1.013543] |
| Rastropy · summary | 1.059 | 1.055 | 1.005× [0.986014, 1.009970] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 23.763× [23.397729, 24.131737] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.132× [1.126170, 1.137005] | Faster | No |
| Rastropy · cards | Rastropy · summary | 20.976× [20.680529, 21.304847] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 25.161 | 24.910 | 62.145 | 63.105 |
| Rastropy · cards | 22.224 | 22.017 | 89.715 | 89.625 |
| Rastropy · summary | 1.061 | 1.057 | 90.273 | 90.414 |

## Return rows · Kepler-69 · 17 files · 51 HDUs

[Raw visits](rows_kepler.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 20.696 | 20.425 | 1.012× [1.008886, 1.020214] |
| Rastropy · cards | 18.461 | 18.216 | 1.015× [1.007948, 1.020257] |
| Rastropy · summary | 0.711 | 0.711 | 0.995× [0.986007, 1.012675] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 29.092× [28.842020, 29.325748] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.118× [1.111533, 1.126694] | Faster | No |
| Rastropy · cards | Rastropy · summary | 26.082× [25.835728, 26.322563] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 20.694 | 20.421 | 61.977 | 62.105 |
| Rastropy · cards | 18.464 | 18.220 | 90.094 | 90.031 |
| Rastropy · summary | 0.714 | 0.713 | 89.492 | 89.551 |

## Return rows · TESS sector 1 · 10 files · 30 HDUs

[Raw visits](rows_tess.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 12.183 | 12.056 | 1.005× [0.999134, 1.010044] |
| Rastropy · cards | 9.617 | 9.648 | 0.999× [0.991112, 1.014505] |
| Rastropy · summary | 0.513 | 0.506 | 1.010× [0.997626, 1.027190] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 23.670× [23.399804, 24.020213] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.256× [1.248531, 1.264237] | Faster | No |
| Rastropy · cards | Rastropy · summary | 18.859× [18.568511, 19.042640] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 12.185 | 12.058 | 62.109 | 63.012 |
| Rastropy · cards | 9.620 | 9.651 | 89.551 | 90.246 |
| Rastropy · summary | 0.516 | 0.508 | 90.051 | 90.262 |

## Return rows · Legacy Surveys DR9 · 2 files · 4 HDUs

[Raw visits](rows_legacy.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 2.626 | 2.624 | 1.004× [0.997667, 1.008456] |
| Rastropy · cards | 2.551 | 2.535 | 0.998× [0.991050, 1.011214] |
| Rastropy · summary | 0.131 | 0.132 | 0.996× [0.970667, 1.017251] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 20.129× [19.713041, 20.333715] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.040× [1.032370, 1.044707] | Inconclusive | No |
| Rastropy · cards | Rastropy · summary | 19.291× [19.084875, 19.601610] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 2.627 | 2.626 | 62.121 | 63.039 |
| Rastropy · cards | 2.553 | 2.537 | 90.398 | 89.699 |
| Rastropy · summary | 0.133 | 0.133 | 89.527 | 89.438 |

## Return rows · SDSS DR16Q · 2 files · 4 HDUs

[Raw visits](rows_sdss.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 3.271 | 3.265 | 1.006× [0.998866, 1.013677] |
| Rastropy · cards | 2.983 | 3.001 | 1.001× [0.991506, 1.008217] |
| Rastropy · summary | 0.133 | 0.132 | 1.012× [0.994941, 1.026184] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 24.440× [23.924077, 25.006419] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.093× [1.087293, 1.097762] | Faster | No |
| Rastropy · cards | Rastropy · summary | 22.489× [21.922243, 22.924552] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 3.272 | 3.264 | 62.047 | 63.066 |
| Rastropy · cards | 2.985 | 3.002 | 89.773 | 90.242 |
| Rastropy · summary | 0.134 | 0.133 | 90.020 | 90.246 |

## Save · Write the full report · 56 files · 222 HDUs

[Raw visits](save.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · fits.info | 75.025 | 75.565 | 0.996× [0.991224, 1.000621] |
| Rastropy · cards | 62.500 | 63.270 | 0.985× [0.983830, 0.989782] |
| Rastropy · summary | 2.761 | 2.742 | 1.002× [0.996270, 1.007891] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · fits.info | Rastropy · summary | 27.126× [26.892880, 27.293600] | Faster | No |
| Astropy · fits.info | Rastropy · cards | 1.200× [1.196797, 1.203601] | Faster | No |
| Rastropy · cards | Rastropy · summary | 22.511× [22.332595, 22.827325] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · fits.info | 75.027 | 75.568 | 61.980 | 62.066 |
| Rastropy · cards | 62.503 | 63.271 | 89.508 | 89.570 |
| Rastropy · summary | 2.764 | 2.744 | 89.762 | 89.723 |

[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Example](../../../examples/fits_file_inventory.py)

These tests describe metadata access on a warm local filesystem.
Headers occupy 1.91 MB across the 5.63 GB archive. No task loads
all image pixels or table columns. These results add no vote to the
[project comparison](../../workflow-timings.md).
