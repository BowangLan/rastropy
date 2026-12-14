# Direct comparison of the two wheels

The primary comparison for this follow-up is wall time to stack
the five numeric columns of all 3,776,789 Fermi events. This is the
case that regressed in the [earlier study](../development238/REPORT.md).
Keep the same inputs, ordering and checks as in the [main design](design.md).
No selection by timing, all 106 runs, one combination per call.

Start two persistent interpreters, one per independently installed
wheel, both pinned to CPU 2. Each prepares its own tables and runs
both its accelerator and stock Astropy with one warmup per role. In
each of 24 rounds, issue one request at a time in one of the 24
permutations of the four roles. Use each permutation once, shuffled
with Python seed 239. Check dispatch on warmups and the full result
state against the stock reference after every call. Exclude worker
setup, IPC, GC and comparisons. Keep the scope costs in the timer.

Report the previous wheel's median divided by the current wheel's
median, the two separate stock-to-candidate ratios and the ratio of
the two stock medians. Resample complete rounds with replacement
10,000 times using NumPy seed 239 and report percentile 95% intervals.
Use the same exploratory direction rule as the main study, with the
two stock medians as the control. Also report whether the entire stock
interval is inside [0.95, 1.05]. These two interpreters could differ
in allocator history, address layout and incidental system load.
This diagnostic does not add a project vote or a workflow.
