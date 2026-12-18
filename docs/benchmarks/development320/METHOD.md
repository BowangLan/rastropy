# H.E.S.S. spectrum fits with shared model covariance

## Scope and controls fixed before timing

Use the same [Gammapy 2.2 tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py),
[seven pinned files](../development292/inputs.json),
[locked environment](../development292/consumer/uv.lock),
[checkpoint observer](../development292/capture.py) and
[product checks](../development292/products.py) as the
[previous sensitivity study](../development292/METHOD.md).
The four observations are H.E.S.S. Crab spectra from the
[public data release](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/).
Verify the tutorial hash before executing any statement.

Use eight independent GitHub runner jobs. On each host pin every
process to the same logical CPU with single-threaded numerical
libraries. Run a complete warmup and then a complete timed visit for
each configuration. Each visit uses a fresh interpreter and directory.
Use a single release wheel per host. Compare these four configurations.

| Code | Configuration |
|---|---|
| A | Original packages without importing Rastropy |
| B | Independent stock repeat |
| C | Rastropy sensitivity, covariance and WStat fit scopes |
| D | The same scopes with shared_model=True for covariance |

Each group of four jobs uses a balanced order. Each configuration
occupies each position once. Each directed pair occurs once in
successive positions. Use `ABDC BCAD CDBA DACB` and
`BDCA DABC ACDB CBAD` in both phases. Retain every visit and any
failure. Do not retry runs based on speed. The earlier published
measurements supply context only.

Measure all 107 original statements with the [worker](worker.py).
Sum monotonic elapsed intervals including both scope edges for the
primary result. Retain CPU time and process peak RSS. Also measure
the sum of both flux estimates (statements 71 and 104, zero based)
and the remainder separately. Count dispatch inside the measured
calls. Exclude interpreter setup, input verification, preparation
imports, interstatement observations, final rendering and file
verification. The tutorial's own input and output remain timed.
Only the entire tutorial represents Gammapy in the project mix.

Require all eight workers per host to match the same stock observations,
including both fit statistics, recorded arrays, state and aliasing at
19 checkpoints, warnings, streams, eight plots and five normalized
products. Allow timestamp and dependent checksum variation under the
previous product rules. Check original method restoration and native
calls for the WStat kernel in C and D. Require identical sensitivity
and WStat counts within a host. Require calls to the shared variance
path in D only. Expect fewer block operations in D as one model lookup
can replace a sequence of block operations. A failure prevents qualification.

For each comparison take the median of the eight timed within-host
ratios. Use 10,000 paired bootstrap resamples with NumPy seed 3172026
and percentile endpoints 2.5 and 97.5. Require the A/B interval inside
[0.95, 1.05] for each timing boundary. For A/D and C/D call a gain only
if the median exceeds 1.05 and the lower bound exceeds one. A regression
requires a median below 0.95 and an upper bound below one. Other changes
are inconclusive. Reaching 100× requires the complete A/D lower bound
to reach 100 with passing observations and a stable control.

## Reproduction

On Linux with Rust, uv, curl and unzip, use a clean checkout. Run
`bash docs/benchmarks/development320/measure.sh 0 "$(mktemp -d)"`.
Use a separate directory and the corresponding index for each of the
other seven jobs. Optionally set `CRAB_INPUTS` to the predownloaded
directory with the exact [input tree](../development292/inputs.json).
