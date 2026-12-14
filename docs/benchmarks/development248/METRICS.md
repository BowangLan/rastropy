# Parquet reading and ZTF variability

[Study](REPORT.md) · [Interactive view](timings.html) · [Audit](AUDIT.json) · [Raw observations](raw/measure.jsonl)

The vector inputs contain the first eight observations of sources with enough visits.
The variability task uses the original shard. Prefixes overlap.

| Input | Records | Vectors | Visits | Good | Retained | Sources | Candidates |
|---|---:|---:|---:|---:|---:|---:|---:|
| Medium | 22,781 | 8,353 | 404,066 | 353,410 | 98,097 | 706 | 231 |
| Large | 128,610 | 45,840 | 2,426,783 | 1,990,364 | 537,317 | 4,397 | 665 |
| Full shard | 899,259 | 311,050 | 18,700,759 | 16,417,450 | 7,473,627 | 47,319 | 17,100 |

## Median elapsed seconds

A and B are stock Astropy calls. For vectors, C forces Astropy on the local subclass
and D uses Rust automatically. For variability, C enables the existing table scope
and D changes the recipe to use packed light curves. The last two windows partition
a single variability invocation. Their medians need not sum to the median total.

| Job | Input | Window | A | B | C | D |
|---|---|---|---:|---:|---:|---:|
| Vector read | Medium | Complete | 0.058758 | 0.053719 | 0.056852 | 0.004286 |
| Vector read | Large | Complete | 0.302158 | 0.323765 | 0.329185 | 0.026327 |
| Vector read | Full shard | Complete | 2.257902 | 2.407585 | 2.333823 | 0.219675 |
| Variability | Medium | Complete | 1.658521 | 1.673463 | 0.204728 | 0.121868 |
| Variability | Medium | Read and filter | 0.185743 | 0.183462 | 0.185056 | 0.117254 |
| Variability | Medium | Catalog and selection | 1.465073 | 1.484084 | 0.014880 | 0.004556 |
| Variability | Large | Complete | 8.938952 | 9.100695 | 0.259529 | 0.127932 |
| Variability | Large | Read and filter | 0.200486 | 0.225960 | 0.229901 | 0.111476 |
| Variability | Large | Catalog and selection | 8.744079 | 8.866831 | 0.033755 | 0.017449 |
| Variability | Full shard | Complete | 105.391411 | 106.372539 | 2.928215 | 1.174118 |
| Variability | Full shard | Read and filter | 2.348438 | 1.786407 | 2.230596 | 0.969072 |
| Variability | Full shard | Catalog and selection | 103.753190 | 104.423405 | 0.735079 | 0.202167 |

## Ratios of medians and 95% intervals

Each bracket gives the paired round bootstrap interval. A value over 1 favors the
denominator. The [prespecified rule](design.md) tests a lower bound of at least 100
and a control interval contained in [0.95, 1.05]. Only complete windows measure jobs.

| Job | Input | Window | A/B control | A/C | A/D | C/D |
|---|---|---|---:|---:|---:|---:|
| Vector read | Medium | Complete | 1.094 [0.963, 1.222] | 1.034 [0.901, 1.172] | 13.710 [12.367, 15.193] | 13.265 [11.978, 15.129] |
| Vector read | Large | Complete | 0.933 [0.866, 1.032] | 0.918 [0.681, 1.038] | 11.477 [9.739, 12.609] | 12.504 [11.616, 15.496] |
| Vector read | Full shard | Complete | 0.938 [0.903, 0.980] | 0.967 [0.862, 1.092] | 10.278 [8.602, 12.821] | 10.624 [8.944, 13.416] |
| Variability | Medium | Complete | 0.991 [0.891, 1.092] | 8.101 [7.365, 8.749] | 13.609 [12.399, 15.140] | 1.680 [1.486, 1.848] |
| Variability | Medium | Read and filter | 1.012 [0.923, 1.070] | 1.004 [0.886, 1.062] | 1.584 [1.446, 1.700] | 1.578 [1.411, 1.777] |
| Variability | Medium | Catalog and selection | 0.987 [0.912, 1.097] | 98.462 [94.793, 105.025] | 321.599 [307.028, 380.688] | 3.266 [3.101, 3.729] |
| Variability | Large | Complete | 0.982 [0.942, 1.022] | 34.443 [20.712, 37.295] | 69.872 [48.132, 73.570] | 2.029 [1.507, 2.978] |
| Variability | Large | Read and filter | 0.887 [0.769, 0.987] | 0.872 [0.530, 1.007] | 1.798 [1.200, 2.051] | 2.062 [1.498, 3.151] |
| Variability | Large | Catalog and selection | 0.986 [0.940, 1.034] | 259.045 [234.567, 293.300] | 501.114 [410.832, 561.652] | 1.934 [1.565, 2.203] |
| Variability | Full shard | Complete | 0.991 [0.976, 1.033] | 35.992 [32.637, 36.999] | 89.762 [83.914, 103.274] | 2.494 [2.364, 2.849] |
| Variability | Full shard | Read and filter | 1.315 [0.991, 1.474] | 1.053 [0.870, 1.113] | 2.423 [1.969, 2.889] | 2.302 [2.142, 2.680] |
| Variability | Full shard | Catalog and selection | 0.994 [0.974, 1.033] | 141.146 [122.264, 150.557] | 513.204 [482.345, 527.485] | 3.636 [3.308, 4.189] |

## Complete jobs

Direction and the 100× check use different criteria. Each call includes file access.
The timing worker's maximum RSS accumulates across all prior jobs.

| Job | Input | Window | C direction | C 100× | D direction | D 100× | Peak MiB |
|---|---|---|---|---|---|---|---:|
| Vector read | Medium | Complete | inconclusive | miss | inconclusive | miss | 150.3 |
| Vector read | Large | Complete | inconclusive | miss | inconclusive | miss | 182.2 |
| Vector read | Full shard | Complete | inconclusive | miss | inconclusive | miss | 413.1 |
| Variability | Medium | Complete | faster | miss | faster | miss | 413.1 |
| Variability | Large | Complete | faster | miss | faster | miss | 413.1 |
| Variability | Full shard | Complete | faster | miss | faster | miss | 925.4 |

## Median process CPU seconds

| Job | Input | Window | A | B | C | D |
|---|---|---|---:|---:|---:|---:|
| Vector read | Medium | Complete | 0.058748 | 0.053733 | 0.056866 | 0.004299 |
| Vector read | Large | Complete | 0.302141 | 0.323609 | 0.329110 | 0.026339 |
| Vector read | Full shard | Complete | 2.256247 | 2.402045 | 2.333264 | 0.217799 |
| Variability | Medium | Complete | 1.658073 | 1.672555 | 0.204713 | 0.121838 |
| Variability | Large | Complete | 8.936264 | 9.096763 | 0.259471 | 0.127831 |
| Variability | Full shard | Complete | 105.314252 | 106.327762 | 2.926523 | 1.164393 |

## Fresh process peak MiB on the largest inputs

One separate invocation per role including imports and validation. The
[raw memory records](raw/rss.jsonl) also give pre-call high-water marks.

| Job | A | C | D |
|---|---:|---:|---:|
| Vector read | 346.8 | 358.4 | 231.1 |
| Variability | 878.9 | 628.1 | 255.1 |
