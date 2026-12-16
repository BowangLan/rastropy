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

## Results

Both [stock jobs](https://github.com/BowangLan/rastropy/actions/runs/49766641700)
used an AMD EPYC 9V74. The enabled dispatch sets were X86_V3 with
X86_V4 and AVX512_ICL, X86_V3 alone and no dispatch extensions beyond
the X86_V2 baseline. Each job ran each setting twice. All six
observations on each machine were identical after plot normalization.

| Runner | System C library | Slew duration in seconds | Reference reproduced |
|---|---|---:|---|
| [Ubuntu 24.04](noble.json) | glibc 2.39 | 56.38383896817553 | Development 271 |
| [Ubuntu latest](latest.json) | glibc 2.43 | 56.383838968175525 | Development 277 diagnostic |

The [verifier](verify.py) decodes the scalar quantity in the
`slew_time` component of transition slot 16 in schedules 4 and 6,
counting from one. The second value is exactly the binary64 neighbor
of the first toward zero, about 7.1 femtoseconds away. Replacing those
two entries, their payload keys and the corresponding digests makes
the entire slot records and normalized observations equal. This
comparison includes the filter transition, slot boundaries and block
durations. There is no tolerance in the within-job comparison.

The [supplementary run](adapted.json) reproduced the second set of
slot values in all four unscored processes. All 32 timed workers
matched its stock digest. These data show that the difference can
occur with stock packages alone. Restricting NumPy dispatch did not
reproduce it on either runner. The host images differ in other ways,
so the cause remains unresolved.
