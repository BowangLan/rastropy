# Can the short-call comparison withstand the repeat check?

This plan follows [the first 18 measurements](v1/README.md) and
precedes running the revised schedule on hosted builds. Keep the
same 897 observations, calls, CPU and elapsed clocks, checks on the
results, order of methods, resampling seed and stability thresholds.
The period search stays on the original schedule. The intervention
changes the number and ordering of Bayesian Blocks visits. It can
test repeatability on these new installations. It cannot isolate a
causal effect of visit order or compare different CPU models.

## Balanced predecessors

Use four timing groups, in order, Astropy, its repeat, Rastropy,
its repeat. Each visit still measures two Blocks calls. The following
cyclic sequence of group indices contains every ordered pair once
including the transition from the end to the start.

```text
0 0 1 0 2 0 3 1 1 2 1 3 2 2 3 3
```

In each set of four rounds we rotate this sequence and randomly
relabel the four groups, then apply each of the four cyclic shifts
of the labels once in random order. The fixed seed is 3821026.
Rotation and relabeling preserve all 16 transitions. A given position
receives each group once per four rounds. A separate untimed visit
with the last label precedes every round. Its answer, path and state
must match the original checks. The [tests](../../../tests/test_timeseries_demo.py)
enumerate every transition, including those initial visits.

Consequently each timed Blocks group follows each group once per
round. The **128 timed visits** comprise eight rounds with four visits
per group in each. Sum the four durations and divide by eight calls
to get the group's time per call in that round. Resample the eight
rounds together, never individual visits. Include outliers and every
timed visit. The initial two untimed single-call comparisons and the
eight untimed preceding visits do not enter the estimates.

## Evaluation

Repeat the same [wheel matrix](../../../.github/workflows/preview-wheels.yml)
across the three platforms, three CPython versions and two Astropy
versions. Require two Rust routes and every answer to match the
installed reference. Report all installations, with any failures
shown. No repeat of a noisy measurement.

Count how many of the 18 Blocks measurements pass **both** repeat
checks on CPU. Also show elapsed time and the unchanged eclipse
comparison separately. Publish raw times, paired ratios for stable
runs and the checks even on unstable runs. Use the [original timing
rule](README.md#timing-and-verification) with 10,000 bootstrap draws.
No pooled speedup or universal stability claim. The exploratory
predecessor diagnostic includes the first timed visit of each new
round using its known preceding group. In the older records it used
the previous timed visit where available. Do not compare raw times
from different builds to infer a solver improvement.

## Fresh installations

After the build checks, repeat the [published installation](download.sh)
in a new environment on each of the same 18 combinations. Keep
the [new jobs](../../../.github/workflows/installed-demo.yml) separate
from the build jobs. Do not choose the better result or pool the clocks.
Use the same two commands and retain all 18 measurements, including
any unstable or failed comparisons. Report how many installations
pass on both occasions for each method and clock. CPU models and
background load can change even for the same platform label.

For both downloads, check every installed package file against
the wheel except the installer-rewritten `RECORD`. Compare the
release assets byte for byte with the build outputs. Check the local
Astropy and Rastropy binaries, both diagnostic modes, both demo
answers and the rendered chart. A separately disabled run must exit 3,
report why it stayed with Astropy, record no timings and still pass
`demo --check`. A CPython patch release on the same ABI is allowed.
