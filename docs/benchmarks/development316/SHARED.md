# Solar measurements in one process

The [first campaign](REPORT.md) measured four separate processes.
Its untuned stock runs used unmodified Astropy without importing
Rastropy. The stock repeat disagreed by more than the decision threshold
on five of nine solar comparisons. On the full atlas, the two stock
fits took 373.17 and 352.10 ms. Their paired interval was 1.052–1.063.
In that design the process and the mode always travel together.

Run a separate [follow-up](shared.py) at **all three** solar sizes.
Keep the source file, preprocessing, model, solver, observations,
batch sizes, scope costs, thread settings and CPU pinning from the
[original protocol](METHOD.md). The [launcher](../../../.github/workflows/continuum-shared.yml)
uses the original setup and replaces only the entry script. Neither
Rastropy code nor the four treatments change.

Within each job, build the inputs, model and reference bindings once
before importing Rastropy. Then import the same extension for all
four modes. The two stock modes never enter an acceleration scope.
Check the original Astropy bindings before and after every batch.
Use one validation round with dispatch tracing in every mode. Require
identical outputs, state, restored bindings and expected dispatch counts.

Use five balanced blocks with the original seed for 20 timed rounds.
Use the same paired estimator, 10,000 matched bootstrap draws with
seed 3162026, the same ±5% stock rule and decision thresholds. Report
the one process peak RSS for the whole job. Never attribute it to
one mode. Keep failures and all timings. Do not pool the two designs,
replace individual rows, or add project votes.

Sharing a process removes fixed differences between worker identities.
It introduces the possibility of carryover through the Python allocator,
library caches and hardware state. Order balance mitigates this but
cannot eliminate it. Different job placements also prevent assigning
a causal explanation to a change between campaigns.
