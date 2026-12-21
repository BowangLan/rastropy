# Comparing the cost of the same eclipse search

The [scientific design](METHOD.md), input table and target list were
[frozen first](https://github.com/BowangLan/rastropy/commit/957af31850d0eeae73df183a510740ee75daaee6).
Run once on seven Linux x86-64 GitHub runners, one per star. Keep
partial logs. No replacement of individual measurements. Practice
uses the first 32 periods per range to check the mechanics. Practice
includes no measurement eligible for the report.

## What the clocks cover

Each interpreter uses one logical CPU and one library worker. Start
from the same compressed observation file. Include reading, selecting,
aligning filters, creating the model, generating grids, entering and
leaving scopes, solving, finding tied maxima, checking inputs and
hashing the outputs. Stop at the end of the long range for the
standard result. Add the timed extension to get the wider result.
Record elapsed and process CPU time for preparation and each range,
plus Linux peak resident memory for the **whole** process including
imports and validation. Exclude archive download and time correction,
process startup, imports, runtime checks, journal writes, and later
scientific analysis from both clocks.

The [example](../../../examples/double_wd_search.py) illustrates the
same fitting calls and first-maximum rule. It omits the audit and will
have different costs. Claim ratios only between implementations
running the same timed audit. Give absolute costs for different
observing windows or ranges. Runner totals count time spent by
individual processes. Jobs may overlap.

## Pairs

Use two stock Astropy visits (`stock`, `control`) and two single-worker
Rust scopes (`rust`, `repeat`) in fresh processes per observing window.
Each process has the same [published binary](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-730d964)
installed. Only the latter two import it. Check the wheel and installed
files, numerical modules, versions, CPU, affinity, source files and
restored Astropy bindings. The order of the two windows alternates
by star. Use [three four-row blocks and a reversed pair](protocol.py)
across the 14 star-window combinations. Each arm occurs three or four
times in each position. The two visits per implementation check
repeatability within the assigned host. They do not estimate
between-host variation for the same object.

## Acceptance and summaries

Retain all 56 process records. Require correct jobs, plans, releases,
finished visits, warning-free execution, positive costs, one worker,
no fallback and identical science on all four visits per combination.
Withhold timings as evidence of acceleration when these checks fail.
Keep the miss or error in the report. Verify the selected trials with
independent Astropy calls and check the generated grids. Score the
labels only after recovery records have been written.

The primary timing comparison uses **process CPU through 2023 over
all three ranges**. For each clock and design sum over all seven
systems using the average of both visits per implementation. Divide
the Astropy sum by the Rust sum. Report the same statistic on every
ordered resample of seven whole stars with replacement, keeping the
four arms, both observing windows and the complete measurements
together. Take the empirical inverse CDF at 2.5% and 97.5% over all
823,543 choices. Apply this same rule to `stock/control` and
`rust/repeat`. Use full precision before rounding. Show a speedup
only if **both** control intervals fit in [0.95, 1.05], the estimated
ratio exceeds 1.05 and its lower endpoint exceeds 1. Require a lower
endpoint of at least 100 for a 100× claim. Report costs and control
spread even when ratios are withheld. Only the primary comparison
supports a primary claim. Report the rest as secondary comparisons.

These are sensitivity checks for the seven selected star and host
pairs. Neither the resampling interval nor the input set establishes
survey-wide performance. No change to the broader ten-project tally.

## Numerical obligations

* The index in `1/H + j × df` is the index in the **whole** band.
  A batch never restarts the frequency sequence. Keep at most 100,000
  trials per batch and move the final boundary to leave at least
  eight. Every integer index in these grids is exactly representable.
* Given per-trial results independent of the other trials, joining
  successive outputs reproduces the whole sequence. The first maximum
  of two sequences is the first maximum of the left unless the
  right strictly improves it. This associative update proves the
  first-maximum rule by induction. Retaining both tie sets on equality
  preserves all maxima. The argument assumes finite scores or
  negative infinity. Fail on any other non-finite power or a band
  with no finite fit.
* [Audit](audit.py) shape, dtype, strides, flags, ownership, aliasing,
  model and input state, and ordered bytes of eight output fields.
  At an Astropy `power == -inf` slot the other six fitted fields
  can contain unset storage. Compare period and power exactly,
  count these slots, and insert a fixed sentinel for the six fields
  **only in the audit**. Never rank an unset fit. Record native call
  counts and any fallback.
* Retain every maximum in each range as increasing rows of four
  little-endian doubles (index, period, relative center, duration).
  Compress them with zlib and encode as base64. Hash all packed
  strict transit masks in order, with little bit order and zero
  padding per row. Compare boundary rows of each 256-row block
  against Astropy. Keep the selected mask's own hash and count.
* Byte digests provide empirical agreement on this runtime under a
  collision-resistance assumption. Per-trial independence, the complete
  public API, other platforms, timing accuracy and physical inference
  require separate arguments. The tests compare streamed and unsplit
  calculations directly on smaller grids and exercise boundary cases.

## Replay

On Linux x86-64 from the project root, choose a new destination
directory. Use one source number from zero through six in the order
in [targets.csv](targets.csv). The script uses uv and the pinned wheel.

```sh
bash docs/benchmarks/double_wd/measure.sh /tmp/double-wd-check 0 practice
bash docs/benchmarks/double_wd/measure.sh /tmp/double-wd-run 0 full
```

Full searches can take hours per source. The
[workflow](../../../.github/workflows/double-wd.yml) archives each
journal independently. Inspect `begin` for the actual revision and
machine. A partial journal records an interruption, never a success.
