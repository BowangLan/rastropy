# Fermi LAT · closing FITS tables and converting positions

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Revision](https://github.com/BowangLan/rastropy/tree/95afb1435ed367e9b59c44f8881e48ad677bce10) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50590138203)

The primary outcome is FITS input to FITS output. Geodetic enables
`accelerate_geodetic()`. Close enables `accelerate_fits_close()`.
Both runs them together. Astropy and Repeat use the original package
in two separate processes. All five arms use one CPU in turn.
The conversion is nested inside the job. The close clock repeats file
handling separately, so it cannot be added to or subtracted from the job.

All **550** measured exports and 20 warm-ups reproduced the
[expected complete FITS files](../development363/expected.json).
The independent close passes checked all 31 retained arrays on 1,550
timed file closes and 70 warm-up closes against
[raw field digests](fields.json).

Times are medians in milliseconds. Ratios are paired medians with
95% bootstrap intervals. The faster arm is in the denominator for
a speedup above 1. If the stock/repeat interval extends outside
[0.95, 1.05], we withhold comparisons for that clock. Process CPU is
diagnostic. Peak RSS includes warm-up, imports and output validation.

At 509,780 rows the separate close replay was 1.127× as fast in the
Geodetic process as in the Stock process. Neither runs a Rust copy in
that replay, and neither calls a coordinate conversion inside this
clock. The cause is unresolved. The method charts show each optimization
on its own. The combined result is measured directly on the complete job.

## LAT week 510 · 17,061 positions

[40 paired rounds](standard.json) · AMD EPYC 9V45 96-Core Processor

| Wall clock | Astropy | Repeat | Geodetic | Close | Both | Stock / repeat |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 10.1260 | 10.0864 | 9.7780 | 10.2208 | 9.7919 | 1.004× [0.995, 1.011] |
| HDUList.close | 0.7288 | 0.7260 | 0.7424 | 0.6850 | 0.6989 | 0.997× [0.984, 1.017] |
| from_geodetic | 0.8377 | 0.8332 | 0.4733 | 0.8305 | 0.4603 | 0.996× [0.988, 1.009] |

| Clock | Comparison | Wall ratio | Result | CPU ratio |
|---|---|---:|---|---:|
| FITS → FITS | Astropy / Geodetic | 1.032× [1.020, 1.041] | Inconclusive | 1.031× [1.020, 1.041] |
| FITS → FITS | Astropy / Close | 0.989× [0.977, 1.005] | Inconclusive | 0.989× [0.977, 1.005] |
| FITS → FITS | Astropy / Both | 1.028× [1.020, 1.036] | Inconclusive | 1.028× [1.020, 1.036] |
| FITS → FITS | Geodetic / Both | 0.997× [0.991, 1.004] | Inconclusive | 0.997× [0.991, 1.003] |
| HDUList.close | Astropy / Geodetic | 0.988× [0.951, 0.998] | Inconclusive | 0.988× [0.951, 0.999] |
| HDUList.close | Astropy / Close | 1.072× [1.032, 1.094] | Faster | 1.072× [1.035, 1.094] |
| HDUList.close | Astropy / Both | 1.037× [1.027, 1.054] | Inconclusive | 1.038× [1.029, 1.053] |
| from_geodetic | Astropy / Geodetic | 1.756× [1.737, 1.800] | Faster | 1.758× [1.734, 1.792] |
| from_geodetic | Astropy / Close | 0.996× [0.979, 1.013] | Inconclusive | 0.996× [0.980, 1.014] |
| from_geodetic | Astropy / Both | 1.789× [1.766, 1.862] | Faster | 1.785× [1.764, 1.860] |

| CPU / memory | Astropy | Repeat | Geodetic | Close | Both |
|---|---:|---:|---:|---:|---:|
| FITS → FITS | 10.1177 | 10.0894 | 9.7757 | 10.2240 | 9.7954 |
| HDUList.close | 0.7328 | 0.7303 | 0.7466 | 0.6890 | 0.7011 |
| from_geodetic | 0.8418 | 0.8368 | 0.4766 | 0.8336 | 0.4633 |
| Peak MiB | 81.4 | 81.4 | 110.4 | 84.0 | 110.4 |

1 input file, 106 preserved gaps and 688,320 output bytes.

## LAT week 500 · 509,780 positions

[30 paired rounds](medium.json) · AMD EPYC 9V45 96-Core Processor

| Wall clock | Astropy | Repeat | Geodetic | Close | Both | Stock / repeat |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 146.5529 | 145.1321 | 138.0238 | 106.5218 | 98.8543 | 1.009× [1.002, 1.014] |
| HDUList.close | 74.0956 | 74.1884 | 65.7461 | 34.5071 | 27.7155 | 1.000× [0.989, 1.008] |
| from_geodetic | 21.5834 | 21.5430 | 11.9894 | 21.4535 | 12.5392 | 1.000× [0.992, 1.013] |

| Clock | Comparison | Wall ratio | Result | CPU ratio |
|---|---|---:|---|---:|
| FITS → FITS | Astropy / Geodetic | 1.060× [1.054, 1.075] | Faster | 1.060× [1.054, 1.075] |
| FITS → FITS | Astropy / Close | 1.376× [1.362, 1.387] | Faster | 1.376× [1.362, 1.386] |
| FITS → FITS | Astropy / Both | 1.486× [1.478, 1.491] | Faster | 1.486× [1.478, 1.491] |
| FITS → FITS | Geodetic / Both | 1.400× [1.386, 1.403] | Faster | 1.400× [1.385, 1.403] |
| HDUList.close | Astropy / Geodetic | 1.127× [1.119, 1.134] | Faster | 1.127× [1.119, 1.134] |
| HDUList.close | Astropy / Close | 2.146× [2.134, 2.160] | Faster | 2.145× [2.133, 2.160] |
| HDUList.close | Astropy / Both | 2.673× [2.657, 2.693] | Faster | 2.672× [2.656, 2.693] |
| from_geodetic | Astropy / Geodetic | 1.793× [1.786, 1.806] | Faster | 1.793× [1.786, 1.804] |
| from_geodetic | Astropy / Close | 1.001× [0.996, 1.012] | Inconclusive | 1.001× [0.996, 1.012] |
| from_geodetic | Astropy / Both | 1.716× [1.709, 1.725] | Faster | 1.716× [1.710, 1.724] |

| CPU / memory | Astropy | Repeat | Geodetic | Close | Both |
|---|---:|---:|---:|---:|---:|
| FITS → FITS | 146.5142 | 145.1218 | 137.9950 | 106.5144 | 98.8350 |
| HDUList.close | 74.0935 | 74.1768 | 65.7341 | 34.4995 | 27.7220 |
| from_geodetic | 21.5897 | 21.5484 | 11.9896 | 21.4524 | 12.5234 |
| Peak MiB | 257.4 | 256.9 | 284.3 | 259.1 | 284.4 |

1 input file, 106 preserved gaps and 20,399,040 output bytes.

## LAT weeks 500–503 · 2,042,312 positions

[20 paired rounds](large.json) · AMD EPYC 9V45 96-Core Processor

| Wall clock | Astropy | Repeat | Geodetic | Close | Both | Stock / repeat |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 604.2677 | 601.8064 | 578.7173 | 445.0292 | 421.0873 | 1.000× [0.994, 1.008] |
| HDUList.close | 285.6784 | 284.0846 | 287.0260 | 126.6470 | 126.7091 | 1.004× [1.000, 1.010] |
| from_geodetic | 65.5073 | 65.2138 | 44.5750 | 65.7434 | 44.8823 | 0.999× [0.996, 1.010] |

| Clock | Comparison | Wall ratio | Result | CPU ratio |
|---|---|---:|---|---:|
| FITS → FITS | Astropy / Geodetic | 1.046× [1.039, 1.056] | Inconclusive | 1.046× [1.039, 1.056] |
| FITS → FITS | Astropy / Close | 1.358× [1.348, 1.371] | Faster | 1.358× [1.348, 1.371] |
| FITS → FITS | Astropy / Both | 1.434× [1.424, 1.454] | Faster | 1.434× [1.424, 1.454] |
| FITS → FITS | Geodetic / Both | 1.374× [1.357, 1.386] | Faster | 1.374× [1.357, 1.386] |
| HDUList.close | Astropy / Geodetic | 0.991× [0.969, 1.001] | Inconclusive | 0.990× [0.969, 1.001] |
| HDUList.close | Astropy / Close | 2.256× [2.240, 2.268] | Faster | 2.256× [2.239, 2.268] |
| HDUList.close | Astropy / Both | 2.258× [2.248, 2.269] | Faster | 2.259× [2.247, 2.269] |
| from_geodetic | Astropy / Geodetic | 1.468× [1.462, 1.477] | Faster | 1.467× [1.462, 1.477] |
| from_geodetic | Astropy / Close | 0.998× [0.992, 1.007] | Inconclusive | 0.998× [0.992, 1.007] |
| from_geodetic | Astropy / Both | 1.455× [1.446, 1.471] | Faster | 1.455× [1.446, 1.471] |

| CPU / memory | Astropy | Repeat | Geodetic | Close | Both |
|---|---:|---:|---:|---:|---:|
| FITS → FITS | 604.1785 | 601.7364 | 578.6447 | 444.9492 | 421.0420 |
| HDUList.close | 285.6618 | 284.0733 | 286.9423 | 126.6573 | 126.6953 |
| from_geodetic | 65.4982 | 65.2147 | 44.5817 | 65.7225 | 44.8775 |
| Peak MiB | 469.4 | 470.1 | 419.0 | 472.2 | 419.0 |

4 input files, 425 preserved gaps and 81,699,840 output bytes.

## LAT weeks 500–507 · 4,076,144 positions

[20 paired rounds](super.json) · AMD EPYC 9V45 96-Core Processor

| Wall clock | Astropy | Repeat | Geodetic | Close | Both | Stock / repeat |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 1,217.0301 | 1,227.5487 | 1,168.9044 | 894.3982 | 863.5459 | 1.003× [0.997, 1.007] |
| HDUList.close | 594.9240 | 599.0966 | 599.3094 | 278.7572 | 278.5088 | 0.996× [0.986, 1.004] |
| from_geodetic | 132.2809 | 132.0506 | 89.9152 | 131.8957 | 90.1459 | 0.997× [0.994, 1.011] |

| Clock | Comparison | Wall ratio | Result | CPU ratio |
|---|---|---:|---|---:|
| FITS → FITS | Astropy / Geodetic | 1.039× [1.031, 1.041] | Inconclusive | 1.041× [1.032, 1.044] |
| FITS → FITS | Astropy / Close | 1.368× [1.358, 1.382] | Faster | 1.368× [1.358, 1.382] |
| FITS → FITS | Astropy / Both | 1.424× [1.416, 1.438] | Faster | 1.424× [1.416, 1.437] |
| FITS → FITS | Geodetic / Both | 1.370× [1.354, 1.378] | Faster | 1.364× [1.351, 1.376] |
| HDUList.close | Astropy / Geodetic | 0.997× [0.986, 1.004] | Inconclusive | 0.999× [0.987, 1.004] |
| HDUList.close | Astropy / Close | 2.132× [2.119, 2.170] | Faster | 2.132× [2.118, 2.170] |
| HDUList.close | Astropy / Both | 2.149× [2.109, 2.169] | Faster | 2.149× [2.109, 2.169] |
| from_geodetic | Astropy / Geodetic | 1.464× [1.456, 1.488] | Faster | 1.464× [1.456, 1.489] |
| from_geodetic | Astropy / Close | 0.998× [0.991, 1.001] | Inconclusive | 0.998× [0.991, 1.001] |
| from_geodetic | Astropy / Both | 1.466× [1.456, 1.489] | Faster | 1.466× [1.457, 1.489] |

| CPU / memory | Astropy | Repeat | Geodetic | Close | Both |
|---|---:|---:|---:|---:|---:|
| FITS → FITS | 1,216.8142 | 1,227.1987 | 1,165.8513 | 894.2584 | 863.3290 |
| HDUList.close | 594.8682 | 599.0293 | 598.4005 | 278.7580 | 278.4287 |
| from_geodetic | 132.2705 | 132.0386 | 89.8936 | 131.8724 | 90.1348 |
| Peak MiB | 811.9 | 811.6 | 838.6 | 813.8 | 838.5 |

8 input files, 852 preserved gaps and 163,054,080 output bytes.

See [the source run and file checksums](pins.json).
