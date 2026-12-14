# ZTF scatter measurements

[Study](REPORT.md) · [Interactive view](timings.html) · [Audit](AUDIT.json) · [Raw observations](raw/measure.jsonl)

## Counts

The two prefixes lie inside the full shard. Source counts refer to per-band object IDs.

| Input | Records | Visits | Good visits | Retained visits | Sources | Candidates |
|---|---:|---:|---:|---:|---:|---:|
| Medium | 8,192 | 144,957 | 127,769 | 93,709 | 1,290 | 666 |
| Large | 65,536 | 1,138,548 | 939,785 | 681,378 | 10,770 | 5,239 |
| Full shard | 899,259 | 18,700,759 | 16,417,450 | 13,148,051 | 160,049 | 84,636 |

## Wall time in seconds

Rows give medians of eight calls per role. A and A₂ run original Astropy. R enables
the Rust table algorithms. B batches the packed light curves by length in Astropy.
B has no grouped table. Times in successive rows overlap.

| Input | Start | A | A₂ | R | B |
|---|---|---:|---:|---:|---:|
| Medium | File | 0.643596 | 0.694924 | 0.186088 | 0.201629 |
| Medium | Visits | 0.472453 | 0.486291 | 0.009600 | 0.030536 |
| Medium | Reduction | 0.419366 | 0.432519 | 0.003025 | — |
| Large | File | 4.465972 | 4.397167 | 0.268004 | 0.311605 |
| Large | Visits | 4.247118 | 4.203030 | 0.061532 | 0.066518 |
| Large | Reduction | 3.712813 | 3.702804 | 0.016145 | — |
| Full shard | File | 69.351895 | 69.900109 | 4.146894 | 3.202386 |
| Full shard | Visits | 66.971051 | 68.188356 | 2.156349 | 0.812690 |
| Full shard | Reduction | 52.412982 | 53.199350 | 0.304534 | — |

File includes local Parquet access, quality cuts, grouping where applicable,
scatter and selection. Visits begins with filtered, packed observations.
Reduction covers just `groups.aggregate(mad_std)`.

## Ratio of medians and 95% paired bootstrap intervals

Values above one favor the denominator. A/A₂ estimates drift between identical
calls. A B/R below one favors the batched algorithm. Direction follows the
[prespecified rule](design.md). For a 100× pass the lower A/R limit must reach
100 and the entire A/A₂ interval must lie within 0.95–1.05.

| Input | Start | A/R | A/A₂ | B/R | Direction | 100× pass |
|---|---|---:|---:|---:|---|---|
| Medium | File | 3.459 [3.306, 3.961] | 0.926 [0.888, 1.094] | 1.084 [1.050, 1.241] | inconclusive | no |
| Medium | Visits | 49.213 [40.361, 52.311] | 0.972 [0.839, 1.100] | 3.181 [2.826, 3.438] | faster | no |
| Medium | Reduction | 138.655 [120.677, 149.186] | 0.970 [0.824, 1.122] | — | faster | no |
| Large | File | 16.664 [13.466, 18.383] | 1.016 [0.919, 1.146] | 1.163 [0.913, 1.340] | faster | no |
| Large | Visits | 69.023 [58.060, 79.350] | 1.010 [0.913, 1.135] | 1.081 [0.957, 1.236] | faster | no |
| Large | Reduction | 229.962 [181.094, 242.698] | 1.003 [0.904, 1.068] | — | faster | no |
| Full shard | File | 16.724 [14.770, 19.434] | 0.992 [0.964, 1.030] | 0.772 [0.681, 0.890] | faster | no |
| Full shard | Visits | 31.058 [28.132, 35.510] | 0.982 [0.963, 1.018] | 0.377 [0.340, 0.414] | faster | no |
| Full shard | Reduction | 172.109 [164.697, 179.103] | 0.985 [0.953, 1.010] | — | faster | yes |

## File workflow resources

Process CPU medians in seconds. Peak resident memory is the cumulative maximum
of the shared process by the end of each tier, including untimed verification.
It cannot be assigned to a single implementation.

| Input | A | A₂ | R | B | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Medium | 0.643619 | 0.693941 | 0.186041 | 0.201609 | 276.5 |
| Large | 4.461126 | 4.378723 | 0.268005 | 0.311424 | 295.8 |
| Full shard | 69.304987 | 69.707871 | 4.140755 | 3.200506 | 1207.4 |

## Time by stage

This additional descriptive analysis uses disjoint **mean** durations in milliseconds
so each row adds to the mean elapsed time before rounding. The first column includes
scope entry where applicable, file reading and quality cuts. The second includes
expanding identifiers, constructing the Table and grouping it. The last includes
candidate selection and scope exit. Each boundary is a wall clock observation.

| Input | Role | Prepare | Build and group | Reduce | Finish |
|---|---|---:|---:|---:|---:|
| Medium | astropy | 184.510 | 85.484 | 441.035 | 0.249 |
| Medium | rastropy | 177.863 | 7.418 | 3.561 | 0.426 |
| Large | astropy | 219.864 | 621.969 | 3735.421 | 0.323 |
| Large | rastropy | 235.361 | 50.836 | 17.558 | 0.771 |
| Full shard | astropy | 2200.551 | 15105.952 | 52459.009 | 3.344 |
| Full shard | rastropy | 1945.941 | 1858.953 | 305.858 | 2.562 |

## How much could faster table operations alone achieve?

For the existing serial program, hold each measured R preparation time fixed
and set all subsequent times to zero. Every resulting trial is a lower bound
on the corresponding total. Medians preserve this ordering. Dividing the A
file median by the R preparation median thus bounds the possible speedup
under this assumption. This is a post hoc calculation. Changing the read
path, overlapping work or changing hardware invalidates the fixed-prefix assumption.

| Input | A file time / 100 (ms) | R preparation median (ms) | Conditional ceiling |
|---|---:|---:|---:|
| Medium | 6.436 | 176.788 | 3.64× |
| Large | 44.660 | 209.970 | 21.27× |
| Full shard | 693.519 | 1764.615 | 39.30× |
