# Lower contention repeat

The original run overlapped CPU 1 tests and a CPU 0 build. Its first
ten completed Fermi comparisons all missed the 5% point control rule.
Retain this run. Repeat the entire Fermi and ZTF designs once, after
the project tests, build and direct two-wheel comparison have exited.
The host remains shared. No claim of exclusive physical cores or
frequency control follows from the Linux affinity setting.

Use the same inputs, archived wheel, driver, stock oracle, dispatch
checks, balancing, thread counts, affinity, statistics and exclusions.
Use fresh processes, start with a fresh install and rerun the reference
and pre-timing correctness comparisons. Do not pool these batches or
choose the most favorable timing. Report both sets of results with
the execution conditions. Treat any change of direction as unresolved.
The direct two-wheel comparison has its own design and is run once.
