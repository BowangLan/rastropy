# CCDData after tiling

Repeat the [same guide and Palomar measurements](../development327/METHOD.md)
with a fifth process. The pinned [prior revision](https://github.com/BowangLan/rastropy/commit/84c165de03f4c81452afa15f4c2cb23b473e1f67)
runs the same public `ccd_arithmetic=True` calls with the original Rust
kernel and source checks. Both builds use the same uv lock, compiler and
release profile. Keep the worker, inputs, control test, per-round batch
sizes and timing boundaries unchanged. The new [driver](run.py) schedules
the same four arms and the extra baseline worker on one CPU. No sample
from the earlier jobs enters the estimates.

| Process | Packages or scope |
|---|---|
| Stock and control | Two unmodified Astropy processes |
| Previous | New build with `accelerate_uncertainties()` |
| Current | New build with `accelerate_uncertainties(ccd_arithmetic=True)` |
| Baseline | Prior build with `accelerate_uncertainties(ccd_arithmetic=True)` |

Both CCD modes and the errors-only scope use default `accelerate_ccdproc()`
for the guide. Scope setup and teardown are timed. Only the full guide
is a project result. The Palomar cases start in memory after the same
overscan subtraction, noise preparation and column background estimate.
Check warnings, arrays and metadata after each invocation. Require
unchanged inputs, the prescribed call routes and restored bindings.
Require all observations to match across all five arms. The guide must
match a complete stock profile. The frames must match the local replay.

Exclude one dispatch audit visit. Each ten-round block uses five cyclic
shifts and their reversals, with randomized labels and row order (seed
3282026). Each process visits every slot twice, and follows each other
process twice, within a block. Use 40 rounds for the guide, 20 each for
medium and large, and 10 for the full exposure. Keep every timed round.

Use median paired ratios of batch means for stock/current, errors/current,
baseline/current and stock/control, with 10,000 paired bootstrap draws
(seed 2842026) and central 95% intervals. Withhold speedups when the
stock/control interval exceeds 0.95–1.05 in either direction. Report a
clear improvement only for a median above 1.05 and a lower bound above
one. The 100× threshold requires the lower bound to reach 100. Show
wall and process time separately plus peak process RSS. Inspect both
slowdowns and gains. Compare only runs on the same host.
