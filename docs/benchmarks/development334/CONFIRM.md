# Four-host confirmation of the row construction study

The [first experiment](REPORT.md) used one job and six paired rounds per
size. Eight of the twelve elapsed-time comparisons had noisy stock
repeats. Retain the complete original study, including every unstable
comparison. This independent experiment tests whether the same work
can be measured reliably across a fixed sample of hosted CPUs.

Use four new hosted jobs. Run all three sizes in each job, rotating
the size order by job index. Use a fresh interpreter for each size,
the original [visit](measure.py), the same lock, inputs, thread limits
and [timing boundaries](METHOD.md). Leave all measurement and library
sources from [the first run](https://github.com/BowangLan/rastropy/tree/718fb2656f135fb3c535d7ed1e494efaf46b2723)
unchanged. The [driver](confirm.py) changes the schedule and records
three extra source digests. Each host and size has one unscored triplet
then two blocks containing all six arm permutations. Shuffle each block
using Python Random seeded once per host and size with 334202612 plus
ten times the host index plus the zero-based size index.

Report **all twelve** elapsed and CPU comparisons using this second
experiment alone. No pooling with the first study, retries, selecting
hosts by performance or choosing the more favorable result. Require the
same observed outputs and files as the first study for each size and
the three native routes on every accelerated warmup. Reject an incomplete
set of four jobs. Include each host's measurements and CPU model.

Use the median across 48 timed pairs for each operation and the median
time per arm across all 48 visits. For a 95% interval conditional on
these four hosts, resample 12 complete rounds with replacement within
each host. Use NumPy default_rng(334202612) with shape (10000, 4, 12)
and the 2.5 and 97.5 percentiles of the 10,000 medians. Use identical
indices for both ratios. Keep the first study's control and decision
rules. For an unstable control, show the times and withhold speedup
on the chart. Regional, hardware and astronomical population effects
are outside these intervals. These measurements have no project vote.

To reproduce, follow the [workflow](../../../.github/workflows/sdss-records.yml).
After the setup in [the first protocol](METHOD.md), replace the last
command with this loop. Run each host index from 0 through 3 on a
separate machine with a new output directory.

```sh
slot=0
for index in 0 1 2; do
    taskset -c "$cpu" .venv/bin/python -sB docs/benchmarks/development334/confirm.py \
        "$slot" "$index" "$out/dr7.gz" "$out"
done
```
