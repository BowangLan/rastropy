# Sensitivity grids with a fixed memory limit

These synthetic arrays repeat six [observed response bins](../development317/audit.json).
Tile the OFF data, exposure ratio and unit-normalization prediction to
4 × 6, 32 × 128, 256 × 128 and 1,024 × 1,024. Ignore every seventh bin,
starting with the first. Use 100 evenly spaced positive normalizations from
1.01 to 2 inclusive. This gives 2,400 through 104,857,600 combinations
of a spectral bin and a trial. The positions in the tile do not represent
independent observations. This diagnostic adds no project votes.

A and B each use the previous single-trial Rust prediction and scalar
significance for every value. C prepares the batched grid, including
its two scalar checks, and looks up all 100 entries. All three return
an array of statistics and significances. Start with the same prepared
plan and first reference statistic. Exclude plan construction, response
evaluation, parameter assignments and root finding. A separate NumPy
prediction with Gammapy's original per-spectrum WStat, masks, ordered
sum and scalar significance produces an independent comparison outside
timing. Check every output byte and verify the inputs after every visit.

Each size uses one fresh hosted runner pinned to one logical CPU.
Use one warmup of A, B and C. Time the six permutations of these three
arms once each in lexicographic order. Every arm occurs twice per
position and every directed pair twice in succession. Retain wall and
CPU nanoseconds and whole-process peak RSS. No automatic timing retries.
Compare A/C with the A/B control using the [same interval method and
thresholds](METHOD.md). With six rounds, sample uncertainty can be large.
The interval describes this runner and these repeats only.

To reproduce a size use the environment in the
[workflow](../../../.github/workflows/crab-grid-scaling.yml)
and replace the matrix size with `crab`, `medium`, `large` or `super`.
