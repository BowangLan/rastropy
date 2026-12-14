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
Rust grouping, table aggregation and direct unique. C streams Parquet batches, uses
column aggregation and calls Astropy unique in a grouping scope.

| Input | Window | A | A₂ | R | C |
|---|---|---:|---:|---:|---:|
| Medium | File | 1.808414 | 1.826391 | 0.210066 | 0.073048 |
| Medium | Visits | 1.608624 | 1.622586 | 0.017956 | 0.014962 |
| Medium | Grouping | 0.045349 | 0.049714 | 0.001742 | 0.001567 |
| Medium | Latest | 0.049406 | 0.042502 | 0.001141 | 0.010293 |
| Medium | Reduction | 1.561178 | 1.565859 | 0.004241 | 0.003743 |
| Large | File | 9.529154 | 9.652957 | 0.279219 | 0.217572 |
| Large | Visits | 9.277045 | 9.306333 | 0.037338 | 0.033132 |
| Large | Grouping | 0.320063 | 0.298860 | 0.005820 | 0.005652 |
| Large | Latest | 0.294556 | 0.310402 | 0.002747 | 0.013978 |
| Large | Reduction | 8.967720 | 8.986301 | 0.015629 | 0.015413 |
| Full shard | File | 106.224396 | 106.003948 | 2.714022 | 2.542724 |
| Full shard | Visits | 103.824492 | 103.933619 | 0.707542 | 0.827222 |
| Full shard | Grouping | 6.720673 | 7.082823 | 0.234821 | 0.221617 |
| Full shard | Latest | 7.408199 | 7.211135 | 0.020766 | 0.191271 |
| Full shard | Reduction | 96.844230 | 96.743488 | 0.194299 | 0.201933 |

File includes local Parquet access, quality cuts, grouping where applicable,
scatter and selection. Visits begins with filtered, packed observations.
Grouping times `group_by` on the constructed table. Reduction times the grouped
`sigma_clipped_stats` callback and catalog assembly. These are parts of File.
Latest separately times `unique(keep="last")`.

## Ratio of medians and 95% paired bootstrap intervals

Values above one favor the denominator. A/A₂ estimates drift between identical
calls. C/R below one favors the alternate route. Direction follows the
[prespecified rule](design.md). For a 100× pass the lower A/R limit must reach
100 and the entire A/A₂ interval must lie within 0.95–1.05.

| Input | Window | A/R | A/A₂ | C/R | Direction | 100× pass |
|---|---|---:|---:|---:|---|---|
| Medium | File | 8.609 [7.344, 9.246] | 0.990 [0.855, 1.127] | 0.348 [0.302, 0.483] | faster | no |
| Medium | Visits | 89.589 [83.625, 101.950] | 0.991 [0.844, 1.107] | 0.833 [0.753, 1.190] | faster | no |
| Medium | Grouping | 26.030 [19.158, 31.002] | 0.912 [0.779, 1.110] | 0.899 [0.668, 1.327] | inconclusive | no |
| Medium | Latest | 43.287 [32.920, 55.683] | 1.162 [1.019, 1.366] | 9.018 [7.074, 11.429] | inconclusive | no |
| Medium | Reduction | 368.091 [216.457, 399.662] | 0.997 [0.840, 1.120] | 0.883 [0.515, 1.027] | faster | no |
| Large | File | 34.128 [25.408, 36.096] | 0.987 [0.911, 1.057] | 0.779 [0.576, 1.173] | faster | no |
| Large | Visits | 248.463 [190.889, 301.667] | 0.997 [0.910, 1.064] | 0.887 [0.704, 1.132] | faster | no |
| Large | Grouping | 54.998 [47.493, 57.136] | 1.071 [0.950, 1.229] | 0.971 [0.777, 1.067] | inconclusive | no |
| Large | Latest | 107.232 [98.210, 122.013] | 0.949 [0.891, 1.036] | 5.089 [4.704, 5.890] | inconclusive | no |
| Large | Reduction | 573.774 [477.558, 642.391] | 0.998 [0.906, 1.065] | 0.986 [0.785, 1.080] | faster | no |
| Full shard | File | 39.139 [32.765, 41.815] | 1.002 [0.956, 1.053] | 0.937 [0.776, 0.979] | faster | no |
| Full shard | Visits | 146.740 [114.438, 161.718] | 0.999 [0.955, 1.048] | 1.169 [0.851, 1.379] | faster | yes |
| Full shard | Grouping | 28.620 [22.284, 41.218] | 0.949 [0.878, 1.018] | 0.944 [0.710, 1.374] | inconclusive | no |
| Full shard | Latest | 356.739 [317.077, 384.639] | 1.027 [0.980, 1.060] | 9.211 [7.501, 11.257] | faster | no |
| Full shard | Reduction | 498.429 [476.716, 520.512] | 1.001 [0.956, 1.055] | 1.039 [0.998, 1.094] | faster | no |

## File workflow resources

Process CPU medians in seconds. Peak resident memory is the cumulative maximum
of the shared process by the end of each tier, including untimed verification.
It cannot be assigned to a single implementation.

| Input | A | A₂ | R | C | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Medium | 1.808141 | 1.825939 | 0.210067 | 0.073058 | 294.4 |
| Large | 9.511744 | 9.640484 | 0.279189 | 0.217565 | 347.9 |
| Full shard | 106.193575 | 105.829211 | 2.712448 | 2.539544 | 974.5 |

## Time by stage

This additional descriptive analysis uses disjoint **mean** durations in milliseconds
so each row adds to the mean elapsed time before rounding. The first column includes
file reading and quality cuts. The second includes scope entry where applicable,
expanding identifiers, constructing the Table and grouping it. The last includes
candidate selection and scope exit. Each boundary is a wall clock observation.

| Input | Role | Prepare | Build and group | Reduce | Finish |
|---|---|---:|---:|---:|---:|
| Medium | astropy | 236.270 | 47.148 | 1556.026 | 0.904 |
| Medium | rastropy | 204.449 | 14.559 | 5.657 | 0.693 |
| Large | astropy | 236.034 | 327.832 | 8942.791 | 0.350 |
| Large | rastropy | 277.914 | 24.958 | 16.476 | 0.574 |
| Full shard | astropy | 2104.830 | 7057.706 | 97482.453 | 2.534 |
| Full shard | rastropy | 2107.044 | 595.420 | 197.288 | 1.649 |

## How much could faster table operations alone achieve?

For the existing serial program, hold each measured R preparation time fixed
and set all subsequent times to zero. Every resulting trial is a lower bound
on the corresponding total. Medians preserve this ordering. Dividing the A
file median by the R preparation median thus bounds the possible speedup
under this assumption. This is a post hoc calculation. Changing the read
path, overlapping work or changing hardware invalidates the fixed-prefix assumption.

| Input | A file time / 100 (ms) | R preparation median (ms) | Conditional ceiling |
|---|---:|---:|---:|
| Medium | 18.084 | 192.732 | 9.38× |
| Large | 95.292 | 244.321 | 39.00× |
| Full shard | 1062.244 | 2049.420 | 51.83× |
