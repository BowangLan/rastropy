# SDSS DR7 catalog construction

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50304461505) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/718fb2656f135fb3c535d7ed1e494efaf46b2723) ·
[Protocol](METHOD.md) · [Correctness and limits](PROOF.md)

Each time is a median of six visits in milliseconds. Ratios are medians
of paired times with 95% bootstrap intervals. Each size used one host.
The FITS job contains the Astropy row constructor. The tuple and dictionary
clocks are separate. **Unstable** means the two stock runs missed the
repeatability threshold. We withhold that speedup in every chart.

## Elapsed time

| Rows | Task | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|
| 10,000 | Astropy rows | 45.458 | 46.815 | 1.540 | — | 0.981× [0.930,1.008] | Unstable |
| 10,000 | FITS to FITS | 59.347 | 60.853 | 15.388 | — | 0.988× [0.943,1.003] | Unstable |
| 10,000 | Python tuples | 4.758 | 4.832 | 0.966 | 4.861× [4.489, 5.191] | 0.988× [0.968,1.022] | Faster |
| 10,000 | Python dictionaries | 9.288 | 9.368 | 1.379 | — | 0.958× [0.937,1.040] | Unstable |
| 105,783 | Astropy rows | 835.577 | 816.665 | 42.065 | — | 1.027× [0.959,1.072] | Unstable |
| 105,783 | FITS to FITS | 970.768 | 952.501 | 169.110 | — | 1.021× [0.961,1.070] | Unstable |
| 105,783 | Python tuples | 41.396 | 42.604 | 5.565 | — | 0.982× [0.942,1.046] | Unstable |
| 105,783 | Python dictionaries | 89.583 | 89.752 | 7.387 | 12.005× [11.705, 12.725] | 1.000× [0.951,1.020] | Faster |
| 528,915 | Astropy rows | 3062.363 | 2931.540 | 108.156 | — | 1.035× [0.901,1.120] | Unstable |
| 528,915 | FITS to FITS | 3755.933 | 3622.057 | 793.121 | — | 1.028× [0.916,1.103] | Unstable |
| 528,915 | Python tuples | 245.230 | 244.157 | 30.041 | 8.138× [7.949, 8.225] | 0.999× [0.984,1.009] | Faster |
| 528,915 | Python dictionaries | 571.446 | 576.235 | 43.331 | 13.201× [13.094, 13.265] | 0.996× [0.988,0.999] | Faster |

## Process CPU time

| Rows | Task | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|
| 10,000 | Astropy rows | 45.436 | 46.815 | 1.540 | — | 0.981× [0.930,1.007] | Unstable |
| 10,000 | FITS to FITS | 59.319 | 60.854 | 15.382 | — | 0.988× [0.943,1.003] | Unstable |
| 10,000 | Python tuples | 4.757 | 4.831 | 0.965 | 4.866× [4.494, 5.201] | 0.987× [0.968,1.022] | Faster |
| 10,000 | Python dictionaries | 9.288 | 9.368 | 1.378 | — | 0.958× [0.937,1.040] | Unstable |
| 105,783 | Astropy rows | 835.447 | 816.440 | 42.057 | — | 1.027× [0.961,1.072] | Unstable |
| 105,783 | FITS to FITS | 970.631 | 952.224 | 168.918 | — | 1.021× [0.963,1.070] | Unstable |
| 105,783 | Python tuples | 41.387 | 42.589 | 5.564 | — | 0.982× [0.942,1.046] | Unstable |
| 105,783 | Python dictionaries | 89.548 | 89.743 | 7.387 | 12.005× [11.699, 12.725] | 1.000× [0.951,1.020] | Faster |
| 528,915 | Astropy rows | 3062.067 | 2929.931 | 108.151 | — | 1.035× [0.902,1.121] | Unstable |
| 528,915 | FITS to FITS | 3753.119 | 3620.415 | 792.867 | — | 1.028× [0.916,1.103] | Unstable |
| 528,915 | Python tuples | 245.220 | 244.109 | 30.040 | 8.138× [7.948, 8.226] | 0.999× [0.984,1.009] | Faster |
| 528,915 | Python dictionaries | 571.339 | 576.140 | 43.320 | 13.232× [13.093, 13.263] | 0.996× [0.988,0.998] | Faster |

## Runs

Peak RSS is the process high-water mark across all configurations,
including the prebuilt records. The first two sizes use the g band.
The third uses all five bands on the same 105,783 quasars.

| Records | CPU | Peak MiB | Visits | FITS output SHA-256 |
|---|---|---:|---:|---|
| [medium](medium.json) | AMD EPYC 9V45 96-Core Processor | 99.2 | 21 | `1d8889572feb8860986fa5cc4e7f5e5b6e4a89c07212c47abf5426f60bf0805a` |
| [large](large.json) | AMD EPYC 9V45 96-Core Processor | 197.6 | 21 | `16bfa006358ab035df26af29b2825450757e0bbe57505bbcbc2492ff967eb8ca` |
| [super](super.json) | Intel(R) Xeon(R) 6975P-C | 638.6 | 21 | `0a595c6338ed5a66ff4f1acb608ab7265e34a4edc904cac5023a6d8f696555a9` |
