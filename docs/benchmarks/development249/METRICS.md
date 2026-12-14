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
and D uses automatic detection. For variability, C enables table acceleration
and D changes the recipe to use packed light curves. The last two windows partition
a single variability invocation. Their medians need not sum to the median total.

| Job | Input | Window | A | B | C | D |
|---|---|---|---:|---:|---:|---:|
| Vector read | Medium | Complete | 0.058366 | 0.055052 | 0.055041 | 0.004784 |
| Vector read | Large | Complete | 0.323961 | 0.307185 | 0.334054 | 0.021288 |
| Vector read | Full shard | Complete | 2.065747 | 2.126208 | 2.075261 | 0.089415 |
| Variability | Medium | Complete | 1.528409 | 1.545993 | 0.204494 | 0.038232 |
| Variability | Medium | Read and filter | 0.188720 | 0.189090 | 0.190347 | 0.034087 |
| Variability | Medium | Catalog and selection | 1.346496 | 1.361197 | 0.015404 | 0.004207 |
| Variability | Large | Complete | 8.865305 | 9.194612 | 0.254891 | 0.058894 |
| Variability | Large | Read and filter | 0.210412 | 0.222096 | 0.223524 | 0.042899 |
| Variability | Large | Catalog and selection | 8.592596 | 8.968537 | 0.032917 | 0.015492 |
| Variability | Full shard | Complete | 114.393492 | 112.786458 | 3.515563 | 0.891407 |
| Variability | Full shard | Read and filter | 2.473042 | 1.832348 | 2.466181 | 0.670618 |
| Variability | Full shard | Catalog and selection | 111.633424 | 110.528788 | 0.977284 | 0.223094 |

## Ratios of medians and 95% intervals

Each bracket gives the paired round bootstrap interval. A value over 1 favors the
denominator. The [prespecified rule](design.md) tests a lower bound of at least 100
and a control interval contained in [0.95, 1.05]. Only complete windows measure jobs.

| Job | Input | Window | A/B control | A/C | A/D | C/D |
|---|---|---|---:|---:|---:|---:|
| Vector read | Medium | Complete | 1.060 [0.928, 1.294] | 1.060 [0.904, 1.301] | 12.200 [11.183, 15.662] | 11.504 [11.006, 13.517] |
| Vector read | Large | Complete | 1.055 [0.960, 1.146] | 0.970 [0.809, 1.105] | 15.218 [13.648, 22.266] | 15.692 [14.432, 20.993] |
| Vector read | Full shard | Complete | 0.972 [0.908, 1.010] | 0.995 [0.941, 1.041] | 23.103 [21.765, 25.799] | 23.209 [21.351, 27.286] |
| Variability | Medium | Complete | 0.989 [0.921, 1.049] | 7.474 [6.374, 8.178] | 39.977 [34.986, 42.208] | 5.349 [4.922, 5.999] |
| Variability | Medium | Read and filter | 0.998 [0.916, 1.096] | 0.991 [0.886, 1.110] | 5.536 [5.096, 6.029] | 5.584 [5.064, 6.223] |
| Variability | Medium | Catalog and selection | 0.989 [0.914, 1.064] | 87.413 [67.112, 102.624] | 320.046 [296.760, 329.826] | 3.661 [3.134, 4.772] |
| Variability | Large | Complete | 0.964 [0.946, 0.999] | 34.781 [18.162, 37.762] | 150.530 [91.222, 165.754] | 4.328 [3.646, 8.530] |
| Variability | Large | Read and filter | 0.947 [0.903, 1.066] | 0.941 [0.460, 1.107] | 4.905 [2.660, 6.014] | 5.210 [4.408, 10.978] |
| Variability | Large | Catalog and selection | 0.958 [0.943, 0.996] | 261.038 [225.712, 276.846] | 554.657 [514.352, 587.012] | 2.125 [1.930, 2.510] |
| Variability | Full shard | Complete | 1.014 [0.987, 1.045] | 32.539 [31.515, 35.876] | 128.329 [121.933, 152.830] | 3.944 [3.569, 4.647] |
| Variability | Full shard | Read and filter | 1.350 [1.044, 1.495] | 1.003 [0.824, 1.216] | 3.688 [3.035, 4.924] | 3.677 [3.288, 4.616] |
| Variability | Full shard | Catalog and selection | 1.010 [0.982, 1.043] | 114.228 [105.685, 120.227] | 500.387 [461.028, 545.458] | 4.381 [4.035, 4.860] |

## Complete jobs

Direction and the 100× check use different criteria. Each call includes file access.
The timing worker's maximum RSS accumulates across all prior jobs.

| Job | Input | Window | C direction | C 100× | D direction | D 100× | Peak MiB |
|---|---|---|---|---|---|---|---:|
| Vector read | Medium | Complete | inconclusive | miss | inconclusive | miss | 150.4 |
| Vector read | Large | Complete | inconclusive | miss | inconclusive | miss | 182.3 |
| Vector read | Full shard | Complete | inconclusive | miss | faster | miss | 428.3 |
| Variability | Medium | Complete | faster | miss | faster | miss | 461.6 |
| Variability | Large | Complete | faster | miss | faster | miss | 466.1 |
| Variability | Full shard | Complete | faster | miss | faster | pass | 953.0 |

## Median process CPU seconds

| Job | Input | Window | A | B | C | D |
|---|---|---|---:|---:|---:|---:|
| Vector read | Medium | Complete | 0.058368 | 0.055045 | 0.055037 | 0.004795 |
| Vector read | Large | Complete | 0.323938 | 0.307030 | 0.334047 | 0.021300 |
| Vector read | Full shard | Complete | 2.062644 | 2.125671 | 2.074213 | 0.089427 |
| Variability | Medium | Complete | 1.527955 | 1.545595 | 0.204480 | 0.038246 |
| Variability | Large | Complete | 8.858455 | 9.192022 | 0.254893 | 0.058883 |
| Variability | Full shard | Complete | 114.250978 | 112.661819 | 3.493853 | 0.885841 |

## Fresh process peak MiB on the largest inputs

One separate invocation per role including imports and validation. The
[raw memory records](raw/rss.jsonl) also give pre-call high-water marks.

| Job | A | C | D |
|---|---:|---:|---:|
| Vector read | 350.9 | 363.5 | 187.2 |
| Variability | 869.3 | 670.9 | 220.8 |

## Five-file comparison with stock Astropy

All [order-3 partitions](raw/shards.json) were checked for correctness.
Only 558 supplies timing data. Good visits pass the quality cuts.
Retained visits also belong to a record with at least 100 good visits.
The totals sum within-file counts without identifying objects across files.

| Pixel | Records | Groups | Visits | Good | Retained | Sources | Candidates |
|---|---:|---:|---:|---:|---:|---:|---:|
| 385 | 835,427 | 7 | 33,926,880 | 28,199,776 | 9,819,939 | 72,615 | 15,853 |
| 386 | 788,558 | 6 | 33,723,829 | 27,144,315 | 11,436,148 | 83,796 | 17,034 |
| 557 | 1,008,991 | 8 | 19,864,205 | 17,363,881 | 6,924,543 | 47,568 | 15,444 |
| 558 | 899,259 | 7 | 18,700,759 | 16,417,450 | 7,473,627 | 47,319 | 17,100 |
| 605 | 807,604 | 7 | 35,187,114 | 27,929,376 | 10,964,801 | 77,863 | 18,661 |
| Total | 4,339,839 | 35 | 141,402,787 | 117,054,798 | 46,619,058 | 329,161 | 84,092 |

The files contain 1,668,366,536 bytes. All 210 observed
column chunks matched [independent PyArrow digests](raw/leaves.json).
Compare the [stock results](raw/survey-stock.jsonl) with the
[installed wheel results](raw/survey-wheel.jsonl).
