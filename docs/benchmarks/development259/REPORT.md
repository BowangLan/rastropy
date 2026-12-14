# Stable ordering and index construction on ZTF DR24

**No full task qualified for 100×.** With batched lookup and stable
numeric sorting enabled, the six end-to-end median ratios against stock
Astropy ranged from 1.60× to 9.93×. The two independent stock runs
varied enough that none of their paired 95% intervals fit entirely
inside the preset 0.95–1.05 band. Treat the results as observations on
one shared machine.

For each case we read warm local Parquet files, build an object ID
index, find all matching rows and return a second indexed table ordered
by right ascension for catalogs or by observation time for visits. This
adds work beyond the [previous lookup study](../development258/REPORT.md).
All times below are medians. Speedups compare stock A with both scopes
on the original Astropy classes.

| Task | Index rows | Stock A | Lookup only | Lookup and sort | Speedup | Paired 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| Catalog | 65,536 | 252.85 ms | 33.65 ms | 36.77 ms | 6.88× | 5.75–7.96× |
| Catalog | 899,259 | 4.26 s | 576.77 ms | 429.71 ms | 9.93× | 8.20–10.84× |
| Catalog | 4,339,839 | 18.35 s | 2.86 s | 2.64 s | 6.95× | 5.69–7.69× |
| Visits | 144,957 | 538.38 ms | 297.76 ms | 305.34 ms | 1.76× | 1.58–2.05× |
| Visits | 1,803,118 | 2.57 s | 1.43 s | 1.40 s | 1.83× | 1.72–2.08× |
| Visits | 18,700,759 | 14.45 s | 10.38 s | 9.03 s | 1.60× | 1.43–1.70× |

## What did the sorter add?

The lookup-only control used the same binary. Adding the stable sorter
reduced the full-task median by a factor of 1.34 (1.15–1.40) on the
899,259-object catalog and 1.15 (1.05–1.23) on the largest set of
visits. The other four intervals included 1. Both medium cases had
higher median times with sorting enabled. The larger speedups over
stock include the benefit of the existing integer lookup.

On the largest visits input, building the index fell from 2.13 s to
1.05 s and computing the final permutation fell from 208 ms to 109 ms.
Gathering the 1,364,819 ordered rows while retaining their index still
took 4.48 s, roughly half of the total. This motivated a separate test
of the existing indexed slicing context.

## What changed when copying the index?

In 84 fresh workers we compared lookup and sorting with and without
`accelerate_indexed_slicing()`. Five of the six paired intervals favored
adding the context. The medium catalog comparison was inconclusive.
For the largest visits case the median time to copy the ordered rows
fell from 5.26 s to 136 ms. The full operation fell from 11.09 s to
4.93 s, a ratio of 2.25 (1.94–2.61), and maximum worker RSS including
validation fell from 1,204 to 1,130 MiB.

This was an exploratory follow-up. Its largest visits case also had
a difference *before* the final gather, 1.20 (1.04–1.49). That difference
cannot be explained by the cost of the gather. These pairs had no
concurrent stock role. Do not multiply the two experiments' ratios.

## Validity and reproduction

All 210 main and 84 follow-up workers agreed with their corresponding
stock output fingerprints, including the stable permutation, ordered
payload and index data. Both journals include the correctness workers
and every timed round. The [method](METHOD.md) describes synthetic target
selection on observed data, warmup, randomization limits, the excluded
pilot and control thresholds. No task supplies a whole-project vote in
the [public-code survey](../development229/SURVEY.md). The algorithmic
argument is [conditional](PROOF.md). Read the [test record](CHECKS.md),
especially the failure on edits after a permutation and the separate
floating-point state limitation.

The [timing tables](METRICS.md), [interactive chart](results.html),
[main results](summary.json) and [paired results](relabel.json) reproduce
from the [main journal](raw/order.jsonl) and [paired journal](raw/relabel.jsonl)
without downloading the survey. Use this revision of the source, the
locked environment and Node.js. The check regenerates the reports in
memory and rejects any difference.

```sh
study=docs/benchmarks/development259
sha256sum --quiet -c "$study/SHA256SUMS"
uv run --locked --no-sync python "$study/publish.py" --check
node "$study/check_chart.mjs"
```
