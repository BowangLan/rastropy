# SDSS benchmarks from Python launch through exit

This experiment uses the [public script runner](../../script-benchmark.md).
It tests whether a benefit remains when users launch the program once.
The earlier [map](../development357/METHOD.md) and
[jackknife](../development309/METHOD.md) experiments began with Python
already initialized. The timing boundaries and machines differ, so each
result has its own stock baseline. These scripts add no project votes.

## Fixed design

All four cases use the original SDSS DR12Q superset, 546,856 rows in
115,951,680 bytes. The [launcher](measure.sh) checks the file digest before
the run. Use separate Ubuntu hosts, each pinned to one logical CPU, a
compiled release wheel, locked uv dependencies, Python 3.12.16 and compiled
bytecode. Set each supported numeric thread limit to one.

| Case | Unchanged script | Selection | Output | Scopes |
|---|---|---|---|---|
| maps | [sky maps](../../../examples/sdss_redshift_maps.py) | 431,105 rows binned | 20 FITS images | header copies and edits |
| medium | [jackknife](../../../examples/sdss_jackknife.py) | 7,441 residuals in one bin | ECSV | jackknife |
| large | same | 55,027 residuals in eight bins | ECSV | jackknife |
| super | same | 283,225 residuals in 199 bins | ECSV | jackknife |

Each case starts three warmup processes and 24 rounds of three processes.
The stock processes run the script directly. The third uses
`python -m rastropy` with the scopes above. Include process startup,
imports, input, computation, output and exit. Exclude the controller,
downloads, builds, per-visit temporary directory setup, result checks and
cleanup. This measures a fresh interpreter with a warmed filesystem.
Do not discard individual measurements or retry noisy results.

Require byte agreement with the original stock warmup, including warnings
and all relative outputs. The accelerated warmup must record the expected
Rust calls. Check the balanced schedule, 10,000 paired bootstrap samples
and stock-repeat gate specified by the runner. Retain all estimates in
the raw reports. Report no supported speedup if the control interval
extends outside 0.95–1.05. Report a gain only when its lower bound exceeds
one and the median exceeds 1.05. Thresholds were fixed before the hosted
runs. Local six-round development tests of both scripts had unstable
controls and do not contribute to the hosted estimates.
