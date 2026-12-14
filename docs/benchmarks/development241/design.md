# Measurement plan for the ZTF variability screen

## Observations and estimands

Use one [IRSA DR24](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
HATS shard in stored order. Time three overlapping prefixes of
8,192, 65,536 and 899,259 object records. These sizes represent 144,957,
1,138,548 and 18,700,759 recorded visits respectively. The input digest
is `d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
The latter size includes every row group in this shard.

Require finite dates, magnitudes and errors, positive errors and zero
catalog flags. Keep objects with more than 25 usable visits. That
sample-size choice is informed by the [Mon R2 variability study](https://doi.org/10.3847/1538-3881/ad2fb0).
Use `objectid` as stored, retaining per-band identities. Compute
`astropy.stats.mad_std` on the magnitude column by object. Select rows
with scatter at least float32(0.10) magnitude. The threshold is a
benchmark choice. This does not reproduce a published classification.

Measure the following within the same calls.

* **File to candidates** includes scope entry and exit, Parquet opening
  and projection, filtering, construction, grouping, reduction and
  materializing the selected table. Local files can be page-cached.
* **Visits to candidates** starts after creating the packed, quality-cut
  arrays. The table roles include expanding identifiers, constructing
  and grouping the table, applying the callback and selecting rows.
  Scope entry is outside this nested clock and exit is inside.
* **Grouped reduction** measures the actual public aggregate call once
  groups exist. Only the three table roles have this clock.

No process startup, import, garbage collection before the call,
verification or data download enters these clocks. Capture CPU time
for the outer workflow and cumulative process peak RSS. Do not credit
the nested intervals as independent workloads.

## Controls and verification

Use the original Astropy class, function and input dtype in all primary
roles. Two identical stock calls operate outside any context. The Rust
role enters `accelerate_tables(aggregate=True)` for each file and retains
Astropy's table and column classes. A competing algorithm works directly
from the contiguous light curves, batches equal-length arrays and calls
Astropy's `mad_std(..., axis=1)` before sorting IDs and selecting rows.
That role only promises identical scientific results. It bypasses the
long table, grouping state and column-by-column metadata behavior.

Run a stock process without Rastropy first and a separate qualification
pass for both alternatives. Require all three tiers to match before
timing. Match the scientific return of every call, plus input, grouped,
key, index, output, selected table and cache observations for the three
table roles. Require empty warning streams, a dispatch trace in the
qualification and warmup calls, and restoration of original bindings.
Check the reference using a separate sorted-order-statistic program.

## Timing and reporting

Pin a fresh worker to logical CPU 2 with numerical pools limited to one
thread, no competing builds or test jobs launched here, and fixed hash
seed. Each size has one warmup per role and eight measured rounds.
Number roles stock, stock control, Rust and batched from zero. Repeat
0132, 1203, 2310 and 3021 twice, rotating the start by tier. This balances
positions and immediate neighbors within each block of four rounds.
Keep every trial. No automatic retries or dropping slow pairs.

For each clock report the ratio of stock and Rust wall medians,
stock/control, and batched/Rust where applicable. Use 10,000 resamples
of whole rounds, seed 241, and 2.5th and 97.5th percentiles. Treat a
direction as exploratory when the control ratio is within 5% of one,
the ratio differs from one by more than 5% and twice the control deviation,
and the interval excludes one. The stricter 100× screen requires the
lower interval bound at least 100× and the entire control interval
within [0.95, 1.05]. Count zero votes toward the ten-project denominator.
This standalone survey exercise can inform implementation choices but
cannot stand for an entire downstream project or a fraction of users.
