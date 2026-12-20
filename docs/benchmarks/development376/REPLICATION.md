# Independent repeat of the hosted unsigned FITS comparison

The [original job](https://github.com/BowangLan/rastropy/actions/runs/50634414429/job/156240324681)
passed all output checks. Its primary comparison had 15 timing gains
and one failed repeat check. The [second run](SECOND.md) used a shared
development machine. Its wide intervals motivate a separate repeat
on hosted infrastructure. Both runs remain in the report.

## Decisions made before the extra run

* Run the [original source](https://github.com/BowangLan/rastropy/tree/a339ff9b4547a8161d901b353965a726bde5d6d6)
  once more on a fresh hosted runner. Request all 16 tasks, unchanged
  inputs, four methods, two independent processes per method,
  48 paired rounds, the same ordering seed and the [same checks](METHOD.md).
  A fresh runner can have the same CPU model.
* Keep the original hosted run as the primary result for the charts.
  Report the additional run separately including every completed task.
  Do not average runtimes across machines or substitute an estimate
  for a failed repeat. Stop after one additional measured run, even
  if the estimates are inconclusive or the machine is noisy.
* For each task compare the original and additional hosted **Astropy
  versus unsigned** classifications. Count a replicated gain only if
  the speedup independently qualifies as faster in both. Apply the
  100× lower-endpoint rule in both for a replicated 100× result.
  Mark comparison unavailable if either estimate is withheld.
  A gain on the shared development machine is a separate observation.
* Treat this as a check on sensitivity to host conditions. It reuses
  the same observations, code and schedule. It adds no new survey
  samples or [project votes](../../workflow-timings.md).
