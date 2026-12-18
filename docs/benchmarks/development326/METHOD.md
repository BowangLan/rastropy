# Tiled L.A.Cosmic measurement plan

Compare the unmodified CCDProc and Astro-SCRAPPY packages with the
same calls under Rastropy. Reuse the [previous protocol](../development325/METHOD.md)
and its pinned inputs, four persistent isolated workers, input preparation,
per-invocation scope costs, stock/repeat stability check, balanced ordering
and [bootstrap summaries](../development284/analysis.py). The
[driver](run.py) drops the single-filter diagnostic and adds a check of
actual detector iterations. The [public jobs](../../../.github/workflows/ccd-lacosmic.yml)
build from source with uv. The consumer lock and Rust build are shared
between the two scoped workers on each host.

| Worker | Calls measured |
|---|---|
| Stock | Original CCDProc |
| Control | A second process with the original packages |
| Previous | `accelerate_ccdproc()` including native separable medians |
| Current | `accelerate_ccdproc(fused_lacosmic=True)` |

Both scoped guide workers also use `accelerate_uncertainties()`. Each
guide invocation runs all 31 selected statements. Time three invocations
per process per round, over 32 paired rounds. The separate Palomar runs
measure a complete `cosmicray_lacosmic` call on an in-memory CCDData
image with sigclip 5, gain 1.1 and read noise 5.0. Time one invocation per
process and round. Collect 16, 12 and 8 paired rounds on 512 × 544,
1,536 × 1,568 and 4,128 × 2,080 pixels respectively. Exclude one initial
dispatch audit visit from timing. Do not remove timed outliers.

Require the same warnings, observation hashes and restored bindings in
every comparison. The new detector must complete one iteration on the
guide and four for every Palomar input. The previous path must execute
five or 17 native filters respectively. Check the original
[guide profiles](../development284/reference.json) and the
[previous independent Palomar observations](../development325/local.json).
Only a stable complete guide measurement can update the project score.

Report the median of per-round ratios with central 95% intervals using
10,000 paired resamples and seed 2842026. Withhold speedups if the stock
repeat interval extends outside 0.95–1.05. Require a median above 1.05
and lower bound above one to call an improvement clear. A 100× success
requires the lower bound to reach 100. Report wall and process time
separately and include process high-water memory.
