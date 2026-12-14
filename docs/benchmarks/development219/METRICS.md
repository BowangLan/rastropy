# Measured elapsed time and memory

Timing includes scope entry and exit. A1 and A2 are independent calls to the same
Astropy recipe in the same paired round. R is the identical recipe in the
Rastropy scope. Each time is a median in milliseconds. Intervals are 95%
paired bootstrap percentiles for the ratio of medians. The final column
applies the [decision rule](REPORT.md#measurement-design) before rounding.
Only the first eight distinct catalog and spectra cases form the main matrix.
The flux repeat and M17 geometry are supplemental.

| Input | Rounds | A1 ms | A2 ms | R ms | A1 / R [95%] | A1 / A2 [95%] | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| SDSS · prepared | 9 | 659.408 | 660.185 | 9.528 | 69.21× [58.53, 104.36] | 0.999 [0.770, 1.379] | faster |
| SDSS · build list | 9 | 1386.566 | 1193.274 | 431.331 | 3.21× [2.22, 3.88] | 1.162 [0.754, 1.452] | A/A unstable |
| Flux · medium | 9 | 185.822 | 253.482 | 2.846 | 65.29× [57.05, 116.82] | 0.733 [0.478, 1.391] | A/A unstable |
| Flux · large | 9 | 1399.895 | 1274.844 | 13.894 | 100.76× [73.82, 108.25] | 1.098 [0.873, 1.278] | A/A unstable |
| Flux · super | 7 | 5888.080 | 5720.513 | 47.205 | 124.74× [100.18, 137.00] | 1.029 [0.901, 1.148] | ≥100× |
| Flux · repeat | 19 | 6266.840 | 6403.640 | 47.129 | 132.97× [101.74, 143.66] | 0.979 [0.892, 1.073] | ≥100× |
| Spectra · medium | 9 | 35.321 | 34.001 | 1.969 | 17.94× [16.55, 22.14] | 1.039 [0.856, 1.242] | faster |
| Spectra · large | 9 | 351.710 | 461.368 | 26.312 | 13.37× [10.92, 19.20] | 0.762 [0.349, 1.207] | A/A unstable |
| Spectra · super | 7 | 1561.841 | 1509.699 | 330.732 | 4.72× [3.96, 6.43] | 1.035 [0.894, 1.268] | faster |
| M17 · WCS | 31 | 76.669 | 75.213 | 68.219 | 1.12× [0.98, 1.21] | 1.019 [0.813, 1.124] | uncertain |

## Starting from an array

This control has a different input representation. It uses one column for
SDSS, or a dense array with a known alternating Jy and mJy layout. A value
below one in the ratio column means starting from the numeric array finished
sooner. Only the SDSS build-list case includes constructing the individual
objects in both A1 and R. The other cases assume those objects already exist.
The control never needs them. It verifies the same scientific values.

RSS includes interpreter, inputs and results in a fresh worker for each
implementation. It measures peak process memory in MiB. The repeat shares
a process across roles and omits per-role RSS. M17 has no direct array control.

| Input | Output shape | Array ms | Array / R [95%] | Astropy MiB | Rastropy MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| SDSS · prepared | 105,783 | 0.4472 | 0.0469 [0.0408, 0.0560] | 266.5 | 198.9 |
| SDSS · build list | 105,783 | 0.5161 | 0.0012 [0.0010, 0.0030] | 266.3 | 198.4 |
| Flux · medium | 16,384 | 0.2429 | 0.0853 [0.0734, 0.1601] | 155.6 | 147.3 |
| Flux · large | 131,072 | 0.6153 | 0.0443 [0.0362, 0.1719] | 299.9 | 216.4 |
| Flux · super | 524,288 | 3.0102 | 0.0638 [0.0486, 0.1696] | 793.9 | 461.2 |
| Flux · repeat | 524,288 | 2.3020 | 0.0488 [0.0375, 0.0764] | — | — |
| Spectra · medium | 4,096 × 64 | 0.4923 | 0.2500 [0.2274, 0.2879] | 145.0 | 145.2 |
| Spectra · large | 32,768 × 64 | 5.3777 | 0.2044 [0.1467, 0.2607] | 205.9 | 192.9 |
| Spectra · super | 131,072 × 128 | 150.8822 | 0.4562 [0.1773, 0.7806] | 531.9 | 506.9 |

The highest ratios arise for long lists of individual measurements. Moving
larger rows makes memory traffic more important. A single machine, process
load and layout limit extrapolation. Wide A/A intervals warrant caution even
when their point estimates are inside the allowed range. No cases were dropped.

[Recorded results](AUDIT.json) · [Driver](campaign.py) · [Independent check](verify.py)
