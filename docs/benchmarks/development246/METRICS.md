# ZTF sigma-clipped statistics

[Study](REPORT.md) · [Interactive view](timings.html) · [Audit](AUDIT.json) · [Raw observations](raw/measure.jsonl)

## Counts

The two prefixes lie inside the full shard. Source counts refer to per-band object IDs.

| Input | Records | Visits | Good visits | Retained visits | Sources | Candidates |
|---|---:|---:|---:|---:|---:|---:|
| Medium | 22,781 | 404,066 | 353,410 | 98,097 | 706 | 231 |
| Large | 128,610 | 2,426,783 | 1,990,364 | 537,317 | 4,397 | 665 |
| Full shard | 899,259 | 18,700,759 | 16,417,450 | 7,473,627 | 47,319 | 17,100 |

## Wall time in seconds

Rows give medians of eight calls per role. A and A₂ run original Astropy. R enables
Rust grouping and table aggregation. C uses Rust grouping and a separate
column aggregation followed by catalog assembly. The time windows overlap.

| Input | Start | A | A₂ | R | C |
|---|---|---:|---:|---:|---:|
| Medium | File | 1.754543 | 1.663547 | 0.195031 | 0.206089 |
| Medium | Visits | 1.570371 | 1.486695 | 0.015137 | 0.016215 |
| Medium | Reduction | 1.526040 | 1.396066 | 0.003613 | 0.003879 |
| Large | File | 8.749192 | 8.828949 | 0.267797 | 0.251636 |
| Large | Visits | 8.477261 | 8.555108 | 0.041270 | 0.040515 |
| Large | Reduction | 8.171872 | 8.254408 | 0.016726 | 0.015128 |
| Full shard | File | 110.592815 | 110.801431 | 3.448570 | 4.106630 |
| Full shard | Visits | 108.890081 | 108.528431 | 1.430154 | 1.434923 |
| Full shard | Reduction | 101.579171 | 100.857206 | 0.207660 | 0.199042 |

File includes local Parquet access, quality cuts, grouping where applicable,
scatter and selection. Visits begins with filtered, packed observations.
Reduction covers `groups.aggregate(sigma_clipped_stats)` for A, A₂ and R.
C includes key selection and building the output table around the column result.

## Ratio of medians and 95% paired bootstrap intervals

Values above one favor the denominator. A/A₂ estimates drift between identical
calls. C/R below one favors column aggregation. Direction follows the
[prespecified rule](design.md). For a 100× pass the lower A/R limit must reach
100 and the entire A/A₂ interval must lie within 0.95–1.05.

| Input | Start | A/R | A/A₂ | C/R | Direction | 100× pass |
|---|---|---:|---:|---:|---|---|
| Medium | File | 8.996 [8.055, 9.744] | 1.055 [0.957, 1.239] | 1.057 [0.949, 1.120] | inconclusive | no |
| Medium | Visits | 103.742 [89.354, 115.720] | 1.056 [0.969, 1.261] | 1.071 [0.929, 1.251] | inconclusive | no |
| Medium | Reduction | 422.418 [345.746, 468.945] | 1.093 [0.953, 1.273] | 1.074 [0.917, 1.316] | inconclusive | no |
| Large | File | 32.671 [30.425, 34.681] | 0.991 [0.968, 1.015] | 0.940 [0.874, 1.176] | faster | no |
| Large | Visits | 205.408 [176.399, 236.711] | 0.991 [0.967, 1.012] | 0.982 [0.790, 1.234] | faster | yes |
| Large | Reduction | 488.571 [470.625, 563.912] | 0.990 [0.969, 1.012] | 0.904 [0.855, 1.145] | faster | yes |
| Full shard | File | 32.069 [28.336, 35.313] | 0.998 [0.971, 1.030] | 1.191 [1.022, 1.337] | faster | no |
| Full shard | Visits | 76.139 [72.056, 103.502] | 1.003 [0.971, 1.032] | 1.003 [0.884, 1.345] | faster | no |
| Full shard | Reduction | 489.161 [445.270, 541.082] | 1.007 [0.972, 1.043] | 0.958 [0.878, 1.074] | faster | yes |

## File workflow resources

Process CPU medians in seconds. Peak resident memory is the cumulative maximum
of the shared process by the end of each tier, including untimed verification.
It cannot be assigned to a single implementation.

| Input | A | A₂ | R | C | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Medium | 1.753733 | 1.653519 | 0.194940 | 0.205020 | 281.5 |
| Large | 8.747310 | 8.826501 | 0.267735 | 0.251636 | 312.7 |
| Full shard | 110.509820 | 110.670375 | 3.447624 | 4.090799 | 907.7 |

## Time by stage

This additional descriptive analysis uses disjoint **mean** durations in milliseconds
so each row adds to the mean elapsed time before rounding. The first column includes
file reading and quality cuts. The second includes scope entry where applicable,
expanding identifiers, constructing the Table and grouping it. The last includes
candidate selection and scope exit. Each boundary is a wall clock observation.

| Input | Role | Prepare | Build and group | Reduce | Finish |
|---|---|---:|---:|---:|---:|
| Medium | astropy | 197.529 | 57.729 | 1605.671 | 0.200 |
| Medium | rastropy | 184.765 | 10.676 | 3.848 | 0.466 |
| Large | astropy | 256.873 | 307.533 | 8193.357 | 0.320 |
| Large | rastropy | 265.105 | 25.326 | 16.115 | 0.473 |
| Full shard | astropy | 2302.108 | 7690.556 | 101203.701 | 4.436 |
| Full shard | rastropy | 2161.919 | 1128.572 | 215.982 | 1.482 |

## How much could faster table operations alone achieve?

For the existing serial program, hold each measured R preparation time fixed
and set all subsequent times to zero. Every resulting trial is a lower bound
on the corresponding total. Medians preserve this ordering. Dividing the A
file median by the R preparation median thus bounds the possible speedup
under this assumption. This is a post hoc calculation. Changing the read
path, overlapping work or changing hardware invalidates the fixed-prefix assumption.

| Input | A file time / 100 (ms) | R preparation median (ms) | Conditional ceiling |
|---|---:|---:|---:|
| Medium | 17.545 | 178.460 | 9.83× |
| Large | 87.492 | 223.519 | 39.14× |
| Full shard | 1105.928 | 2273.805 | 48.64× |
