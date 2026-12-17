# How much does NumPy dispatch change these results?

Two fresh processes on the same AMD EPYC 9V74 80-Core Processor used one logical CPU,
the same release build and the same input files. The second process
set `NPY_DISABLE_CPU_FEATURES=X86_V4`. Each process compared stock
and scoped results on five tasks and three sampling methods.
All 30 pairs matched within their respective settings, including
the 10 pairs that dispatched integrated sampling to Rust.

## Matching whole observations

The counts compare each set of 15 stock observations with the
[timing records](REPORT.md) and [local probes](local.json). Each
observation includes hashes of all products, layouts and warnings.
The larger local injection probes used only the scoped integrated path.

| Setting | NumPy float64 exp / sin / cos | Hosted | Local |
|---|---|---:|---:|
| default | X86_V4 / X86_V4 / X86_V4 | 12/15 | 2/15 |
| reduced | X86_V3 / X86_V3 / X86_V3 | 5/15 | 15/15 |

The five timed jobs ran on different processors. These columns
show which settings reproduced all three archived observations
of each task. A match does not identify a runner's CPU features.

| Task | Matching settings |
|---|---|
| M67 · 4 stars | default |
| M67 · 16 stars | default |
| M67 · 64 stars | reduced |
| M67 · image smoothing | default |
| SDSS · spectrum smoothing | default |

## Stock Astropy compared across settings

Each row compares arrays in the original output units. For M67
injection, the first product is the rendered stars before addition
and the final measurement is the change in aperture sum. For
smoothing the first product is the normalized kernel and the final
measurement is the filtered field or spectrum. Scale is the largest
absolute final value in the default run. Counts use numerical
inequality, so signed zeros compare equal. [All products](cpu.json)
include the injected plate and separate table columns.

| Task | Method | First changed | Max abs. Δ | Final changed | Max abs. Δ | Scale |
|---|---|---:|---:|---:|---:|---:|
| M67 · 4 stars | integrate | 14/1,121,481 | 2.8422e-14 | 0/4 | 0 | 3609.8 |
| M67 · 4 stars | center | 14/1,121,481 | 7.1054e-15 | 0/4 | 0 | 3627.9 |
| M67 · 4 stars | oversample | 12/1,121,481 | 2.8422e-14 | 0/4 | 0 | 3610 |
| M67 · 16 stars | integrate | 56/1,121,481 | 1.1369e-13 | 0/16 | 0 | 4619.6 |
| M67 · 16 stars | center | 48/1,121,481 | 5.6843e-14 | 0/16 | 0 | 4638 |
| M67 · 16 stars | oversample | 48/1,121,481 | 5.6843e-14 | 0/16 | 0 | 4619.8 |
| M67 · 64 stars | integrate | 232/1,121,481 | 1.1369e-13 | 1/64 | 1.4552e-11 | 5034.8 |
| M67 · 64 stars | center | 202/1,121,481 | 1.1369e-13 | 0/64 | 0 | 5065.3 |
| M67 · 64 stars | oversample | 183/1,121,481 | 5.6843e-14 | 0/64 | 0 | 5035.1 |
| M67 · image smoothing | integrate | 4/81 | 8.6736e-19 | 31,090/1,121,481 | 3.638e-12 | 12843 |
| M67 · image smoothing | center | 0/81 | 0 | 0/1,121,481 | 0 | 12870 |
| M67 · image smoothing | oversample | 4/81 | 1.3878e-17 | 106,735/1,121,481 | 3.638e-12 | 12844 |
| SDSS · spectrum smoothing | integrate | 2/17 | 1.7347e-18 | 89/3,827 | 5.6843e-14 | 561.28 |
| SDSS · spectrum smoothing | center | 15/17 | 2.7756e-17 | 3,364/3,827 | 2.2737e-13 | 564.13 |
| SDSS · spectrum smoothing | oversample | 0/17 | 0 | 0/3,827 | 0 | 561.31 |

The feature mask can affect many operations at once. These data
cannot isolate an individual transcendental or bound rounding on
other machines. There is no speed measurement in this comparison.
See the [public job](https://github.com/BowangLan/rastropy/actions/runs/50060271280), [driver](compare_cpu.py)
and [reproduction instructions](README.md).
