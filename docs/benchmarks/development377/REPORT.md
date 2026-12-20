# FITS table imports and sky maps

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md) ·
[Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50640061415) ·
[Measured sources](https://github.com/BowangLan/rastropy/tree/4ecf505c02f5e4b5da9e339d76dd686f79f07dd4)

Compare **Astropy** to **Rastropy · masks** for the effect of
`accelerate_fits_tables(masks=True)`. The default option checks for
complete tables. Rust ran for both DR12 inputs, with a measured gain
only on the larger table. The new option
supplied NaN tests for every case except the small DESI fiber table.
Each sky-map time includes the corresponding read.

AMD EPYC 7763 64-Core Processor · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · release build.

Times are medians in ms. Multipliers are medians of within-round
ratios with paired 95% bootstrap intervals. Withhold the multiplier
when either first-to-repeat interval leaves 0.95–1.05. A gain
requires a median above 1.05 and lower endpoint above one. A slowdown
requires a median below 0.95 and upper endpoint below one. A 100×
result needs a lower endpoint of at least 100.

## How much faster was the new option?

| Catalog | Rows | Read | Read and write the map |
|---|---:|---:|---:|
| DESI · fiber map | 3,466 | 0.985× [0.981114, 0.987889] | 0.986× [0.983487, 0.990415] |
| DESI · exposures | 9,594 | 0.974× [0.968955, 0.983354] | 0.976× [0.971759, 0.985934] |
| SDSS · DR12 sample | 16,384 | 0.966× [0.962114, 0.975648] | 0.970× [0.963718, 0.978551] |
| SDSS · DR12 superset | 546,856 | 1.385× [1.370612, 1.402540] | 1.263× [1.252798, 1.274864] |
| Fermi · LAT events | 3,776,789 | 1.142× [1.127583, 1.146696] | 1.130× [1.118538, 1.136920] |
| Legacy · DR9 sweep | 2,014,996 | 1.992× [1.970520, 2.020441] | 1.871× [1.844480, 1.896193] |
| SDSS · DR16Q | 750,414 | 1.430× [1.396425, 1.445826] | 1.417× [1.383273, 1.430918] |
| SDSS · DR16 superset | 1,440,615 | 1.229× [1.209082, 1.245165] | 1.216× [1.196159, 1.228450] |

## DESI · fiber map

[Raw visits](fibers.json) · 48 rounds · 3,466 rows ·
70 columns · 5 masked · 0 warnings

The 43 floating-point fields contain 0 NaNs
in 0 fields. There are 6,889 masked elements
including blanks. The map counts 3,466 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 24.831 | 24.977 | 0.995× [0.987957, 1.000499] |
| Table.read | Rastropy · default | 25.245 | 25.026 | 1.007× [1.002639, 1.016229] |
| Table.read | Rastropy · masks | 25.175 | 25.465 | 0.994× [0.983334, 1.003086] |
| Read, bin and write FITS | Astropy | 27.066 | 27.294 | 0.996× [0.986802, 0.999838] |
| Read, bin and write FITS | Rastropy · default | 27.471 | 27.238 | 1.010× [1.002152, 1.013979] |
| Read, bin and write FITS | Rastropy · masks | 27.435 | 27.668 | 0.993× [0.982376, 1.005909] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 0.984× [0.979214, 0.988359] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 0.985× [0.981114, 0.987889] | Inconclusive | No |
| Table.read | Rastropy · default | Rastropy · masks | 0.999× [0.995189, 1.003649] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 0.985× [0.981351, 0.990435] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 0.986× [0.983487, 0.990415] | Inconclusive | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 0.999× [0.995413, 1.003979] | Inconclusive | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 24.834 | 24.975 | 27.069 | 27.277 | 84.113 | 84.113 |
| Rastropy · default | 25.244 | 25.029 | 27.474 | 27.241 | 86.285 | 86.344 |
| Rastropy · masks | 25.180 | 25.463 | 27.438 | 27.652 | 86.168 | 86.379 |

## DESI · exposures

[Raw visits](exposures.json) · 48 rounds · 9,594 rows ·
26 columns · 0 masked · 0 warnings

The 15 floating-point fields contain 0 NaNs
in 0 fields. There are 0 masked elements
including blanks. The map counts 9,594 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 12.125 | 12.329 | 0.987× [0.982351, 0.990657] |
| Table.read | Rastropy · default | 12.304 | 12.322 | 1.001× [0.993488, 1.009167] |
| Table.read | Rastropy · masks | 12.466 | 12.601 | 0.991× [0.984267, 0.994191] |
| Read, bin and write FITS | Astropy | 14.498 | 14.711 | 0.987× [0.983451, 0.989944] |
| Read, bin and write FITS | Rastropy · default | 14.705 | 14.741 | 1.003× [0.995026, 1.010406] |
| Read, bin and write FITS | Rastropy · masks | 14.870 | 15.002 | 0.993× [0.986753, 0.998834] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 0.987× [0.984076, 0.989758] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 0.974× [0.968955, 0.983354] | Inconclusive | No |
| Table.read | Rastropy · default | Rastropy · masks | 0.989× [0.982682, 0.997232] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 0.988× [0.981982, 0.990780] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 0.976× [0.971759, 0.985934] | Inconclusive | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 0.992× [0.984239, 0.999739] | Inconclusive | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 12.129 | 12.332 | 14.501 | 14.714 | 84.004 | 84.164 |
| Rastropy · default | 12.308 | 12.326 | 14.708 | 14.744 | 86.086 | 86.094 |
| Rastropy · masks | 12.470 | 12.604 | 14.873 | 15.001 | 86.293 | 86.270 |

## SDSS · DR12 sample

[Raw visits](standard.json) · 48 rounds · 16,384 rows ·
23 columns · 0 masked · 21 warnings

The 10 floating-point fields contain 0 NaNs
in 0 fields. There are 0 masked elements
including blanks. The map counts 16,384 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 13.891 | 14.074 | 0.987× [0.981896, 0.992728] |
| Table.read | Rastropy · default | 13.880 | 13.956 | 0.994× [0.991556, 0.996987] |
| Table.read | Rastropy · masks | 14.325 | 14.288 | 1.007× [1.003932, 1.011079] |
| Read, bin and write FITS | Astropy | 16.332 | 16.549 | 0.989× [0.983042, 0.993747] |
| Read, bin and write FITS | Rastropy · default | 16.356 | 16.405 | 0.996× [0.990223, 1.000054] |
| Read, bin and write FITS | Rastropy · masks | 16.808 | 16.798 | 1.006× [1.001469, 1.011128] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 1.003× [0.996832, 1.009441] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 0.966× [0.962114, 0.975648] | Inconclusive | No |
| Table.read | Rastropy · default | Rastropy · masks | 0.965× [0.958900, 0.975438] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 1.002× [0.995391, 1.007610] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 0.970× [0.963718, 0.978551] | Inconclusive | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 0.974× [0.967680, 0.978590] | Inconclusive | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 13.891 | 14.078 | 16.335 | 16.552 | 84.238 | 84.234 |
| Rastropy · default | 13.884 | 13.960 | 16.360 | 16.408 | 86.473 | 86.379 |
| Rastropy · masks | 14.329 | 14.292 | 16.811 | 16.802 | 86.301 | 86.297 |

## SDSS · DR12 superset

[Raw visits](medium.json) · 30 rounds · 546,856 rows ·
23 columns · 0 masked · 21 warnings

The 10 floating-point fields contain 0 NaNs
in 0 fields. There are 0 masked elements
including blanks. The map counts 546,856 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 78.684 | 78.913 | 1.003× [0.991149, 1.014068] |
| Table.read | Rastropy · default | 60.655 | 61.065 | 0.997× [0.987828, 0.999560] |
| Table.read | Rastropy · masks | 56.933 | 56.891 | 0.998× [0.991922, 1.012442] |
| Read, bin and write FITS | Astropy | 102.563 | 103.144 | 1.003× [0.988671, 1.011361] |
| Read, bin and write FITS | Rastropy · default | 84.920 | 85.418 | 0.996× [0.985543, 1.004121] |
| Read, bin and write FITS | Rastropy · masks | 81.076 | 80.854 | 1.004× [0.991035, 1.014584] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 1.296× [1.287208, 1.315203] | Faster | No |
| Table.read | Astropy | Rastropy · masks | 1.385× [1.370612, 1.402540] | Faster | No |
| Table.read | Rastropy · default | Rastropy · masks | 1.061× [1.051728, 1.073558] | Faster | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 1.204× [1.190249, 1.236001] | Faster | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 1.263× [1.252798, 1.274864] | Faster | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 1.050× [1.039071, 1.059278] | Faster | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 78.684 | 78.906 | 102.563 | 103.129 | 197.820 | 197.902 |
| Rastropy · default | 60.659 | 60.970 | 84.918 | 85.423 | 199.852 | 199.980 |
| Rastropy · masks | 56.938 | 56.891 | 81.024 | 80.852 | 200.312 | 200.152 |

## Fermi · LAT events

[Raw visits](fermi.json) · 24 rounds · 3,776,789 rows ·
23 columns · 0 masked · 0 warnings

The 16 floating-point fields contain 0 NaNs
in 0 fields. There are 0 masked elements
including blanks. The map counts 3,776,789 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 1,659.303 | 1,666.491 | 0.996× [0.989345, 1.003796] |
| Table.read | Rastropy · default | 1,653.965 | 1,660.332 | 0.996× [0.985016, 1.007046] |
| Table.read | Rastropy · masks | 1,461.528 | 1,470.891 | 0.996× [0.990288, 1.005210] |
| Read, bin and write FITS | Astropy | 1,790.385 | 1,796.810 | 0.995× [0.987528, 1.006300] |
| Read, bin and write FITS | Rastropy · default | 1,784.542 | 1,791.199 | 0.995× [0.985626, 1.007428] |
| Read, bin and write FITS | Rastropy · masks | 1,589.739 | 1,600.222 | 0.998× [0.990911, 1.006967] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 0.999× [0.992462, 1.007849] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 1.142× [1.127583, 1.146696] | Faster | No |
| Table.read | Rastropy · default | Rastropy · masks | 1.138× [1.125491, 1.152225] | Faster | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 0.998× [0.992695, 1.007434] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 1.130× [1.118538, 1.136920] | Faster | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 1.126× [1.115012, 1.141200] | Faster | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 1,659.183 | 1,666.370 | 1,790.257 | 1,796.670 | 765.473 | 765.758 |
| Rastropy · default | 1,653.852 | 1,660.214 | 1,784.413 | 1,790.429 | 767.828 | 767.945 |
| Rastropy · masks | 1,461.410 | 1,470.805 | 1,589.637 | 1,600.105 | 768.070 | 767.867 |

## Legacy · DR9 sweep

[Raw visits](legacy.json) · 24 rounds · 2,014,996 rows ·
115 columns · 7 masked · 34 warnings

The 88 floating-point fields contain 47,688 NaNs
in 5 fields. There are 1,978,620 masked elements
including blanks. The map counts 2,014,996 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 1,385.270 | 1,404.456 | 0.994× [0.978623, 1.007449] |
| Table.read | Rastropy · default | 1,397.969 | 1,399.933 | 1.001× [0.989826, 1.011801] |
| Table.read | Rastropy · masks | 696.082 | 698.844 | 0.996× [0.989436, 1.003571] |
| Read, bin and write FITS | Astropy | 1,485.110 | 1,503.389 | 0.995× [0.978797, 1.006501] |
| Read, bin and write FITS | Rastropy · default | 1,498.198 | 1,497.677 | 1.000× [0.991592, 1.011815] |
| Read, bin and write FITS | Rastropy · masks | 794.867 | 799.058 | 0.996× [0.989565, 1.003297] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 0.989× [0.979939, 0.997950] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 1.992× [1.970520, 2.020441] | Faster | No |
| Table.read | Rastropy · default | Rastropy · masks | 2.020× [1.992567, 2.031777] | Faster | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 0.989× [0.980666, 0.998699] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 1.871× [1.844480, 1.896193] | Faster | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 1.888× [1.871028, 1.904797] | Faster | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 1,385.153 | 1,403.488 | 1,484.992 | 1,501.781 | 1,002.383 | 1,002.504 |
| Rastropy · default | 1,397.881 | 1,399.855 | 1,498.080 | 1,497.592 | 1,004.445 | 1,004.504 |
| Rastropy · masks | 696.041 | 698.647 | 794.808 | 799.012 | 1,005.488 | 1,005.352 |

## SDSS · DR16Q

[Raw visits](large.json) · 18 rounds · 750,414 rows ·
183 columns · 19 masked · 0 warnings

The 123 floating-point fields contain 36,555 NaNs
in 17 fields. There are 37,563 masked elements
including blanks. The map counts 750,414 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 1,337.149 | 1,346.285 | 0.989× [0.979787, 1.003719] |
| Table.read | Rastropy · default | 1,335.326 | 1,340.084 | 1.010× [0.991274, 1.020568] |
| Table.read | Rastropy · masks | 935.238 | 928.992 | 1.004× [0.995165, 1.012648] |
| Read, bin and write FITS | Astropy | 1,374.463 | 1,383.178 | 0.990× [0.979309, 1.002972] |
| Read, bin and write FITS | Rastropy · default | 1,374.194 | 1,377.057 | 1.011× [0.992129, 1.018725] |
| Read, bin and write FITS | Rastropy · masks | 972.588 | 966.253 | 1.004× [0.996173, 1.011585] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 0.999× [0.974553, 1.026410] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 1.430× [1.396425, 1.445826] | Faster | No |
| Table.read | Rastropy · default | Rastropy · masks | 1.434× [1.402452, 1.460235] | Faster | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 1.000× [0.974112, 1.025770] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 1.417× [1.383273, 1.430918] | Faster | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 1.415× [1.389414, 1.445782] | Faster | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 1,337.041 | 1,346.179 | 1,374.384 | 1,383.068 | 1,746.988 | 1,747.609 |
| Rastropy · default | 1,335.199 | 1,339.946 | 1,374.087 | 1,376.944 | 1,749.945 | 1,749.160 |
| Rastropy · masks | 935.143 | 928.888 | 972.486 | 966.177 | 1,750.305 | 1,750.266 |

## SDSS · DR16 superset

[Raw visits](super.json) · 18 rounds · 1,440,615 rows ·
97 columns · 2 masked · 0 warnings

The 48 floating-point fields contain 0 NaNs
in 0 fields. There are 3,345 masked elements
including blanks. The map counts 1,440,615 rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|
| Table.read | Astropy | 1,313.525 | 1,312.080 | 1.006× [0.974382, 1.018174] |
| Table.read | Rastropy · default | 1,307.725 | 1,316.103 | 1.000× [0.986785, 1.007387] |
| Table.read | Rastropy · masks | 1,073.309 | 1,067.377 | 1.003× [0.991782, 1.012122] |
| Read, bin and write FITS | Astropy | 1,385.503 | 1,381.987 | 1.002× [0.975388, 1.018165] |
| Read, bin and write FITS | Rastropy · default | 1,377.551 | 1,386.007 | 0.999× [0.989636, 1.009273] |
| Read, bin and write FITS | Rastropy · masks | 1,143.788 | 1,140.481 | 1.005× [0.991297, 1.013363] |

| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---|---:|---|---|
| Table.read | Astropy | Rastropy · default | 1.003× [0.992447, 1.017083] | Inconclusive | No |
| Table.read | Astropy | Rastropy · masks | 1.229× [1.209082, 1.245165] | Faster | No |
| Table.read | Rastropy · default | Rastropy · masks | 1.223× [1.211967, 1.227002] | Faster | No |
| Read, bin and write FITS | Astropy | Rastropy · default | 1.002× [0.994472, 1.018216] | Inconclusive | No |
| Read, bin and write FITS | Astropy | Rastropy · masks | 1.216× [1.196159, 1.228450] | Faster | No |
| Read, bin and write FITS | Rastropy · default | Rastropy · masks | 1.206× [1.196906, 1.212518] | Faster | No |

| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | Repeat CPU ms | Peak MiB | Repeat MiB |
|---|---:|---:|---:|---:|---:|---:|
| Astropy | 1,313.418 | 1,311.959 | 1,385.389 | 1,381.864 | 2,481.934 | 2,481.984 |
| Rastropy · default | 1,307.622 | 1,316.006 | 1,377.443 | 1,385.903 | 2,484.211 | 2,484.383 |
| Rastropy · masks | 1,073.247 | 1,067.322 | 1,143.718 | 1,140.413 | 2,484.539 | 2,484.543 |

Peak worker memory includes setup and checks. The input file is local
and warm. The small DR12 sample is part of the superset. The DR16
files overlap. The two DESI tables share a file. Each clock and row
describes a particular operation. This study adds no votes to the
[project comparison](../../workflow-timings.md).

[Record and binary identifiers](pins.json) · [Verification](verify.py) ·
[Expected values](reference.jsonl) · [Table and file state](observed.jsonl)
