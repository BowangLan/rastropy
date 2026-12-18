# Measuring CCDData with and without Rastropy

The [public jobs](../../../.github/workflows/ccd-arithmetic.yml) build
with uv and use the [CCDProc environment](../development267/consumer/uv.lock).
Use the [balanced protocol](../development325/METHOD.md) and
[controller](../development325/run.py) with a new [worker](run.py).
Each tier uses one CPU, four persistent processes and the same input.

| Process | Treatment |
|---|---|
| Stock | Original Astropy and CCDProc |
| Control | Independent repeat with the original packages |
| Previous | `accelerate_uncertainties()` |
| Current | `accelerate_uncertainties(ccd_arithmetic=True)` |

Both scoped guide runs also use `accelerate_ccdproc()` with default
arguments. Each invocation includes scope entry and exit. Check dispatch
in one untimed warm-up, then time every visit in the balanced schedule.
Keep all observations. Check every product, warning, input and restored
binding. Require the same observations from all four arms. The guide
must match a [known stock profile](../development284/reference.json).
Only this complete guide can count as a project result.

The guide runs 31 statements three times per process per round for 32
rounds. The other jobs use the [same Palomar exposure and noise
model](../development313/METHOD.md). Each process measures gain
multiplication, background subtraction, copying and subtraction followed
by multiplication. The two-step operation shares one scope. Each call
starts with the overscan-corrected frame and standard deviations in memory.
Exclude loading, preparation and verification from those timings.

| Tier | Pixels | Missing errors | Rounds | Calls per case and process per round |
|---|---:|---:|---:|---:|
| Medium | 512 × 544 | 14,156 | 16 | 5 |
| Large | 1,536 × 1,568 | 42,547 | 12 | 3 |
| Super | 4,128 × 2,080 | 141,300 | 8 | 1 |

Report wall and process time per call, median ratios of paired batch
means with central 95% bootstrap intervals (10,000 resamples, seed
2842026) and peak process RSS. Withhold speedups when the stock/repeat
interval leaves 0.95–1.05. Require a median above 1.05 and lower bound
above one for a clear improvement. A 100× success requires the lower
bound to reach 100. Compare within each row.

The [first launch](https://github.com/BowangLan/rastropy/actions/runs/50270715180)
stopped at the guide warm-up because the controller called its own
dispatch check recursively. Before reviewing any timing results, restart
the complete four-tier study on the corrected revision. Use only this
restart for all estimates. The change saves the original guide check
before replacing the controller binding. The worker is unchanged.
