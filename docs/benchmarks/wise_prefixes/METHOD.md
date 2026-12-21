# Can we review the same WISE visits faster?

The [earlier experiment](../wise_history/README.md) spent much of its
time deciding whether to flag a new observation once Rastropy had
reduced the cost of fitting the past. Here we keep the data, science
rule and output fixed. We change the review code and the fitting
library independently.

## Four programs

| Fit every history using | Review earlier visits | Name in records |
|---|---|---|
| Astropy | One decision at a time | `astropy` |
| Rastropy | One decision at a time | `direct` |
| Astropy | Up to 2,048 decisions at once | `astropy_batch` |
| Rastropy | Up to 2,048 decisions at once | `direct_batch` |

The [individual program](../../../examples/wise_history.py) and
[batched program](../../../examples/wise_prefixes.py) use the same
`fit`, `bright` and `save` functions. The latter first checks that the
inputs fit the shorter domain. Its review also validates the prepared
arrays and fit sequence. Time all those checks. Use the same 8,989
updates on 582 pairs of WISE sources. Never use the visit under review
or any later measurement in a fit. The [science plan](../wise_history/METHOD.md)
defines this retrospective decision problem. Measure throughput when
replaying a collection, not the response time for one incoming event.

## Checks before timing

Run each of the four programs in a new process with detailed tracing,
starting with the original Astropy program. Require each program
to reproduce the [previous Astropy result](../wise_history/record.json)
and the new reference. Check all 17,978 input slices and priors, 81,398
boundary values, each fitted baseline and mask, individual flags,
updates and output CSV bytes. Independently reconstruct each
classification. Require 17,978 measured-data Rust calls in each
Rastropy trace. Reject warnings, changed data or bindings and unexpected
imports. Trace only these four processes. Keep the original fits and
output. The [equivalence argument](PARITY.md) describes what depends
on the installed numerical implementation.

## Timed work and controls

Run a single hosted Linux x86-64 job pinned to one logical CPU.
Use the same [public wheel](../../releases/preview-20261221-c4cadf2/builds.json),
CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5, one-thread settings and
[input preparation](../wise_history/TIMING.md) as the earlier study.
Record file hashes, CPU model, affinity and exact versions. Time
input validation and fitting, review and writing the whole CSV
through file close. Exclude imports, archive and environment checks,
preparing the visits, the post-run comparisons and data analysis.
Record CPU time and elapsed time for each stage and the total. Keep
process peak resident memory including interpreter and loaded data.
Check all result hashes and state after each timed visit.

Use a separate fresh-process repeat of each program as a control.
Warm up all eight arms once and retain those visits outside the
scored sample. Run **16 paired rounds**, one fresh process per arm
and round. Draw two independent orderings from the same Python
`random.Random(8152026)` stream. For each eight-round block, shuffle
the labels, then construct rows from all eight starting positions
with offsets 0, 1, −1, 2, −2, 3, −3, 4 modulo eight. Shuffle the
rows. Every arm occupies every position once per block. Every
distinct ordered pair occurs once as neighbors within the rows.
Keep every run, including slow machines and failed attempts.
Do not retry scored visits or discard outliers.

## Interpretation

The **primary comparison** changes only the import in the batched
program and measures total CPU time. Report the same change for
individual review. Measure batching separately at fixed solver.
Label the comparison that changes both choices explicitly. Show
all results, including elapsed time, review alone, fitting alone,
writing and peak process memory. Never mix samples across studies.

Use [paired whole-round resampling](../record_checks.py) with
replacement, 10,000 draws, NumPy seed 8152026 and linear 2.5th and
97.5th percentiles for the median of the paired ratios and savings.
Report separate time medians. For each comparison and clock, withhold
the ratio if either same-program repeat interval goes outside
[0.95, 1.05]. Call a result faster for a median above 1.05 with a
lower bound above one, slower for a median below 0.95 with an upper
bound below one, and otherwise inconclusive. Require a lower
bound of at least 100 for a 100× claim. These are descriptive
intervals for the recorded host. Neither their width nor the number
of visits represents uncertainty over different surveys or machines.
