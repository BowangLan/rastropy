# Timestamp exchange on NEOWISE and Fermi LAT

**None of the six file-to-ISO measurements qualified for 100×.**
Median ratios ranged from 7.67× to 70.48×. The paired intervals for
the two stock processes crossed at least one of the preset 0.95 and
1.05 limits in every comparison. Treat these as descriptive numbers
on one Linux host. The scope includes the full conversion from warm
local survey files to formatted UTC text, custom parsing and ISO output.

[Methods and reproduction](METHOD.md) · [Verification](CHECKS.md) ·
[All 42 results](METRICS.md) · [Interactive comparison](results.html) ·
[Raw worker records](raw/clock.jsonl) · [Summary](summary.json)

| Survey | Rows | Distinct strings | Astropy A | Astropy B | Rastropy | A/C and 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| NEOWISE | 16,384 | 51 | 589 ms | 559 ms | 14 ms | 41.70× [24.42, 57.80] |
| NEOWISE | 131,072 | 209 | 4.666 s | 4.742 s | 66 ms | 70.48× [30.17, 92.03] |
| NEOWISE | 732,246 | 309 | 27.009 s | 26.105 s | 538 ms | 50.17× [38.83, 58.79] |
| Fermi LAT | 16,384 | 16,384 | 567 ms | 551 ms | 74 ms | 7.67× [6.23, 12.31] |
| Fermi LAT | 131,072 | 131,072 | 4.497 s | 4.516 s | 337 ms | 13.35× [9.39, 15.16] |
| Fermi LAT | 1,048,576 | 1,048,576 | 34.423 s | 35.245 s | 3.047 s | 11.30× [10.80, 13.08] |

### What explains the difference

Many detections share the same exposure in NEOWISE. The largest
file has only 309 distinct microsecond strings across 732,246 rows.
The scoped code parses each distinct string once and reconstructs
two Julian date arrays in the original order. The **custom parse stage**
alone took 13.876 s for A and 34.000 ms for C, a median ratio of
408.13×. The A/B interval was 0.928–1.029. Reading the file, creating UTC
times and writing two complete string arrays still cost time. Peak
worker RSS through the main endpoint was 409 MiB for A and 328 MiB for C.

Every microsecond timestamp in the Fermi prefixes was distinct.
The dictionary attempt stops early and the native code processes the
entire batch. The largest parse took 18.103 s for A and 718 ms for C.
Opening FITS, reading event times and converting TT to UTC took about
a second in C. Peak worker RSS through the main endpoint increased from
477 MiB in A to 510 MiB in C. Stage medians need not sum to the median
total. The direct trailing-Z ISOT parser is a separate measurement.

The six prefixes are correlated. Each case checks a timestamp exchange
pattern inspired by SunPy. No file prefix counts as a completed
[astronomy workflow](../../workflow-mix.md).
