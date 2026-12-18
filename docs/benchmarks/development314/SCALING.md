# Covariance scaling protocol

This is a constructed stress test. The tutorial itself used one and
five parameters. Take the observed five-parameter covariance matrix
from the [joint Crab fit](audit.json) and repeat it on a block diagonal.
The extra blocks are copies, never new observations.

| Case | Blocks | Parent width | Selected width | Cycles per visit |
|---|---:|---:|---:|---:|
| Single model | 1 | 5 | 5 | 512 |
| Medium | 10 | 50 | 25 | 128 |
| Large | 50 | 250 | 125 | 32 |
| Super | 200 | 1,000 | 500 | 4 |

Within each cycle obtain a subcovariance for alternating model blocks
in reversed block order, change the first variance and set the block
back. Alternate between twice its original value and the original.
Check that every visit ends with all parent and last child bytes restored.
The super case touches a million-element parent. These sizes measure
matrix scaling, with no claim about typical model counts.

Use one isolated interpreter per configuration pinned to the same CPU
on the local shared host. Use the [balanced order](../development275/schedule.py)
in three four-round blocks with a traced warmup outside the timing.
The stock and repeat configurations import Gammapy without Rastropy.
Time a complete batch, including scope entry and exit for Rastropy.
The NumPy comparison uses precomputed indices and omits Gammapy objects,
parameter lookup and restoration. It supplies an arithmetic baseline.
Keep data preparation, reference checks, garbage collection and dispatch
tracing outside timed rounds. Check clock validity, input and output
bytes, owner identity and bindings after each visit. Include warmup and
earlier allocations in cumulative peak RSS.

Report the median time per cycle and median of 12 paired ratios.
Apply the [tutorial thresholds](METHOD.md) with the same bootstrap
seed, keeping unstable controls and regressions. Scale experiments
do not contribute to project qualification.
