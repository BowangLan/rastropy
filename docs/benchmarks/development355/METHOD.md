# Sparse transit searches on ZTF DR24

The [ZTF survey driver](../../../benchmarks/transit_survey.py) searches
1, 8 and 32 stars in the same order as the [earlier experiment](../development283/METHOD.md).
It uses the first qualifying r-band light curves from the pinned tile 558,
2,048 trial periods from 1 to 10 days and five durations from 5 to 80 minutes.
The [second sample](../development283/HOLDOUT.md) uses 4, 16 and 64 white
dwarf candidates from four different tiles. It uses 512 periods from 1 to
40 days and five durations from 2 to 32 minutes. The selection and both
grids are unchanged. The second sample has already been used in prior
development. It is a separate workload, not a blind test.

From the repository root at the timed revision, use two fresh output
directories on Linux x86-64 with AVX2, uv and the Rust toolchain.

```sh
out=$(mktemp -d)
bash docs/benchmarks/development355/measure.sh "$out/field" ztf
bash docs/benchmarks/development355/measure.sh "$out/candidates" holdout
```

The [workflow](../../../.github/workflows/transit-sparse.yml) runs each
command on a separate host. Each builds release wheels from the current
checkout and [the previous implementation](https://github.com/BowangLan/rastropy/tree/64809885072d1ae11c61fb9583d5b7ff34af35ec).
Only the BLS kernels may differ in the package sources. The harness checks
the native binaries against their wheels and requires distinct hashes.
It pins the measurements to one logical CPU, with numerical thread counts
and Rust workers set to one. Stock and Repeat use unmodified Astropy in
independent processes. Each arm runs once unscored, then eight times in
a balanced order using the original schedules. Keep every round.

The clock starts after reading the selected data, before entering the
scope. It includes constructing the grid, scaling magnitudes and errors,
fitting all trials, selecting each maximum, building masks and models
and leaving the scope. Source selection, disk I/O, imports and result
comparison are outside the clock. Peak process RSS includes setup.
Compare all fields, input state, winning indices, masks, models, warning
lists, version tuples, dispatch counts and binding restoration within
each tier. Require the same outputs across all four arms and all rounds
on that host. CPU-dependent photometry rounding can affect even stock
Astropy across hosts. See the [observed example](../development283/PARITY.md).

Report medians for wall time and CPU time. Form ratios within each
round, then bootstrap their median by drawing eight rounds with
replacement 10,000 times with NumPy seed 3552026. Use linear 2.5 and
97.5 percentiles. The stock over repeat interval must fit inside
0.95–1.05 for a speed claim. Require a lower bound above 1.05 for
a gain and at least 100 for a 100× claim. Show the ratios and intervals
even if those checks fail. The largest tier of each sample is primary.
These are supporting survey analyses. Neither changes the ten-project
denominator or substitutes for the complete Kepler notebook.
