# Table.read on SDSS DR12Q and ZTF DR24

[Protocol](SURVEY.md) · [Raw visits and field hashes](survey.json) ·
[Revision](https://github.com/BowangLan/rastropy/tree/1e3522d1f19d6751f18a0b47957a545029e7e29b)

One CPU on AMD EPYC Processor (with IBPB). Each table has 18 measured rounds.
Times are median milliseconds including scope overhead. Brackets give
95% bootstrap intervals for paired ratios. Suppress a speedup whenever
the stock repeat interval extends outside 0.95–1.05. The two SDSS
files overlap. These runs contribute no project votes.

## Elapsed

| Source | Rows | Astropy | Repeat | Rastropy | Stock / Repeat | Stock / Rastropy | Verdict |
|---|---:|---:|---:|---:|---|---|---|
| SDSS DR12Q subset | 131,072 | 15.551 | 15.466 | 16.569 | 0.958× [0.879, 1.108] | — | Unstable |
| SDSS DR12Q superset | 546,856 | 611.957 | 600.163 | 494.080 | 1.039× [0.898, 1.183] | — | Unstable |
| ZTF DR24 visits | 2,475,295 | 172.792 | 161.080 | 133.047 | 1.097× [0.958, 1.380] | — | Unstable |

## Process CPU

| Source | Rows | Astropy | Repeat | Rastropy | Stock / Repeat | Stock / Rastropy | Verdict |
|---|---:|---:|---:|---:|---|---|---|
| SDSS DR12Q subset | 131,072 | 15.537 | 15.439 | 16.254 | 0.965× [0.879, 1.108] | — | Unstable |
| SDSS DR12Q superset | 546,856 | 611.622 | 598.744 | 487.867 | 1.043× [0.899, 1.187] | — | Unstable |
| ZTF DR24 visits | 2,475,295 | 165.819 | 160.597 | 132.989 | 1.090× [0.961, 1.324] | — | Unstable |

The peak process RSS was 189.4 MiB including data verification.
The stock, repeat and scoped calls produced the same recorded metadata
and field bytes in every visit. The full SDSS file emitted 21 warnings
per visit with matching messages, categories, source basenames and line
numbers. All remaining visits were warning-free.
