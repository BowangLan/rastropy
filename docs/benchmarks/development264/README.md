# Lensing and radio workflow checks

[Interactive measurements](results.html) · [Build and worker digests](observations.json) · [Project results](../../workflow-notes/project-results.json)

Open the HTML file from a local checkout to switch between samples and
inspect each paired timing. The plot uses elapsed seconds without a log
transform. Each view scales its longest bar to the available width.

| Study | What was checked | Evidence limit |
|---|---|---|
| [Lensing](lensing/README.md) | Dependency failure, mock samples, chain, log probabilities, random state, warning messages and plot | The complete sampler needs a shared method alias. The draws are simulated. |
| [Radio](radio/README.md) | Survey cube, mask, WCS, moments, column density, rendered figures and a separate infrared map comparison | The live ESA archive redirected to maintenance. The IRSA image has a different calibration. |
| [Model grid](grid/README.md) | Exact output bytes from original classes and local import, stability checks against a second Astropy baseline | Synthetic performance study. The grid has no independent project weight. |

The ten projects reflect the [selected public recipes](../../workflow-mix.md).
The current evidence qualifies zero for 100×. The new empirical observations
cover two previously unverified recipes in part. The unadapted end-to-end
paths, full-state equivalence and population frequency remain open.

## Check the published measurements

```bash
study=docs/benchmarks/development264
uv run --locked --no-sync python -m checks.workflow_notes
uv run --locked --no-sync python -m pytest -q tests/test_workflow_observations.py
uv run --locked --no-sync python -B -S "$study/report.py"
node "$study/check_chart.mjs"
```

These commands need no observation downloads. The ten worker records are
verified against their own source and lock digests. The index binds the
supplement manifest to the project records. The negative tests perturb
captured outputs, route counts, failure state, warnings, timing totals,
closure and restoration. The chart script derives each data series
from the published measurements. Node checks all five selections against
the embedded observations. The checks detect inconsistencies. Re-running
each study is necessary to assess another environment or an implementation
change.

## Implementation checks

The [first implementation](https://github.com/BowangLan/rastropy/commit/10a5643760f2e29557b7e2caec7b608614c3ad06)
passed 53 focused density tests. Astropy 7.2.4's `test_lambdacdm.py`
gave 764 passes, 23 skips and eight expected failures in each arm.
The scoped upstream run reported one search and 186 reuses.
The installed CPython 3.12 release wheel in the extended environment
passed 22,478 tests with two optional CCDProc modules skipped, 11 warnings
and 389 passing subtests. The two modules passed 378 tests in a separate
CCDProc environment. The earlier [x87 state discrepancy](../development263/CHECKS.md)
did not recur here. Its cause remains unresolved.

The [benchmark addition](https://github.com/BowangLan/rastropy/commit/dc78c76e06af40bb4c6f0250d48c39952b7ca583)
passed 209 focused tests. The [dispatch reporting revision](https://github.com/BowangLan/rastropy/commit/358c8360e2949a8fef3b97cc05e22eff7edafe67)
passed 220 focused tests including the eleven observation checks. Its
rebuilt wheel retained the same Rust binary. Original lens and radio
timings remain attributed to the initial implementation.
