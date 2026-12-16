# A second Astroplan reference

The [first hosted attempt](https://github.com/BowangLan/rastropy/actions/runs/49764173733/job/153306303466)
stopped after the unscored stock worker. The [record](adapted01.json)
failed the comparison to [development 271](../development271/measurements.json).
Schedules 4 and 6 out of ten each have 31 slots, eleven observing
blocks and a changed slot digest. The normalized observation differs
in no other field. No performance results from this job are eligible.

A [previous independent job](../development277/reused.json) already
observed that specific second signature in four separate processes.
The [diagnostic](../development277/README.md#scheduling-and-upstream-tests)
could not identify the slot fields that differed.

## Supplementary experiment

Preserve the first failure and use a separate [launcher](slots.sh).
The [worker](slots.py) requires the complete normalized stock
observation to equal one of the **two previously published**
signatures in the diagnostic archive. A third signature fails. The
entire same-machine comparison then uses **the same stock record**
for all arms and rounds. No worker can select its own reference.
Each visible plot must still match prior pixels at the same position
with the same target order in that job.

The four unscored workers now retain the encoded fields passed to
the slot digest and their numeric bytes. Require the same content
across all four before measuring anything. Verify the digest of each
slot list against the corresponding schedule and each array against
its recorded SHA-256. The observer only adds instrumentation to the
unscored round. The [timing protocol](METHOD.md#comparisons-fixed-before-publication)
and all timed worker code stay unchanged. The complete run still uses
two corrections to the upstream guide. It cannot qualify as a speedup
for the original tutorial.

To reproduce the additional comparison from the root of a full checkout,
run the following command on a compatible Linux host.

```sh
bash docs/benchmarks/development282/slots.sh "$(mktemp -d)"
```

## Stock-only control

The [local stock](local-stock.json) and [local accelerated](local-current.json)
unscored runs agree. They reproduce the first signature. The hosted
stock failure reproduced the second. The processors and system libraries
differ, so a comparison between the machines cannot identify the cause.

Test one variable within a machine. Run six new stock processes with the
same consumer and tutorial. Start with native dispatch, restrict NumPy
to at most X86_V3, then its X86_V2 baseline, and repeat those settings
in reverse. Record the actual enabled features in every process. If the
CPU lacks X86_V4, the first two settings coincide. Check that each set
of enabled features yields a stable observation. An unknown signature
fails the check. This test can establish whether restricting NumPy
dispatch is sufficient to reproduce both historical observations on a
given machine. It cannot isolate a particular instruction or prove the
cause of a historical run.

Use the [two runner labels](../../../.github/workflows/astroplan-stock.yml)
as separate replications with no speed claim. Each runs the same command.

```sh
bash docs/benchmarks/development282/stock.sh "$(mktemp -d)"
```
