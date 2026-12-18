# Joint profile stress tests

[Code](scaling.py) · [Original six-bin observation](../development317/SCALING.md)

All four sizes are **synthetic**. Cycle the six ON counts, OFF counts,
mask and predicted counts from one real H.E.S.S. response. Give each
spectrum its own data arrays and evaluator. Share the source and the
single normalization parameter, with error 0.3 and variance 0.09.
A regular 1–10 TeV axis supplies the shape. The preloaded response
avoids computing energy redistribution. Replication adds no astronomical
information. The complete [tutorial](METHOD.md) uses four distinct
observations and determines the project score.

| Size | Spectra | Bins per spectrum | Total bins |
|---|---:|---:|---:|
| Four | 4 | 6 | 24 |
| Medium | 16 | 512 | 8,192 |
| Large | 64 | 2,048 | 131,072 |
| Super | 256 | 4,096 | 1,048,576 |

Use a single logical CPU and single-threaded numerical libraries.
Each of four processes prepares a fresh set of spectra per visit.
Measure one batch of 128 `Datasets.models` lookups and then a separate
`Fit.stat_profile` call at twelve linearly spaced normalizations from
1.01 through 2.0. The clocks include scope entry and exit. Exclude
preparation, explicit garbage collection before each clock and output
checks. Peak memory is process-wide.

Compare stock Gammapy, a second stock process, covariance block
acceleration and the same acceleration with `shared_model=True`.
Both accelerated profile calls also use the WStat fit scope.
Only accelerated workers import Rastropy. For each size run one warmup
with dispatch tracing, then twelve timed visits per worker using the
[balanced schedule](../development275/schedule.py) in three blocks.
Use the same paired bootstrap method, seed, control cutoff and
decision thresholds as the [complete tutorial](METHOD.md).

Verify separate returned containers referencing the same model,
parameter and parent matrix, one stock evaluation per spectrum,
eleven Rust WStat evaluations per spectrum, no warnings, unchanged
source buffers, final evaluator caches, restored bindings and parameter
value, profile values, last predictions and covariance bytes. Preserve
every visit. The archived commands are in the
[workflow](../../../.github/workflows/crab-shared-scans.yml).
