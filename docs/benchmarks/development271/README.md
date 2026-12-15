# Astroplan scheduling and visibility windows

[All comparisons](REPORT.md) · [Interactive results](results.html) · [Timing protocol](METHOD.md) · [Process records](measurements.json)

An observing run alternates long lists of dates with short requests
for the beginning, midpoint and end of an exposure. The old scope could
drop a whole night from memory when asked about three dates. The
[persistent Rust index](../../../rust/src/epoch_rows.rs) keeps the exact
two-word dates across calls. It has separate bounded tables for each
routine. Astropy and ERFA still compute each previously unseen date.

## What changed in the selected example

The [upstream tutorial](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst)
stopped on its 45th step in all four processes. It calls
`prior_schedule` at line 322 without defining that name. We checked the
failure and preceding observations. No timing claim applies to this
version.

With [two name corrections](../../../benchmarks/observing_schedule.py)
on every arm, all 84 steps completed. The new scope measured **1.63×
over stock Astropy** and **1.27× over the prior scope**. These are
ratios of median times over eight paired rounds. The 95% intervals
were 1.56–1.71× and 1.21–1.33×. The two stock arms had a ratio of
1.009 with interval 0.990–1.031. Their entire interval passed the
required 5% screen.

| Corrected schedule | Stock | Prior scope | New scope |
|---|---:|---:|---:|
| Median time | 23.05 s | 17.93 s | 14.13 s |
| Peak RSS | 176.2 MiB | 177.8 MiB | 177.8 MiB |
| Earth-position rows evaluated inside the scope | — | 32,081 | 5,572 |
| Precession-nutation rows evaluated inside the scope | — | 31,669 | 5,160 |

The two row counts come from separate calls with tracing enabled.
Within the scope, 94,744 and 58,972 requested rows reached the two
routines. The new index reduced each list to 4,931 new date pairs
plus 641 or 229 one-row checks on complete hits. Scheduling logic,
coordinate transformations, table operations and plotting still run.
[Implementation details and assumptions](../../coordinates.md#interleaved-observing-grids)
explain why a row can be reused and where the proof ends.

All 36 corrected workers agreed on the captured observations, including
ten schedules, 1,808 constraint evaluations, nine score arrays, 526
observer cache entries and 272 recorded warning messages per worker.
All 72 new-scope plots across nine processes matched a stock raster
with the same target order at that step. For the original failure
prefix, one of the two new-scope plots had such a match. The scientific
curves matched in both cases. Target order can vary across processes
and affect colors. We have no proof of arbitrary plotting behavior,
unobserved Python state or the equivalence of network lookups.

This is the corrected version of one of the [ten selected workflows](../../workflow-mix.md).
Its result stays below 100× and the original program still fails.
The separate catalog measurements have no project weight.

## Catalog measurements

We evaluated the first 64, 256 and 1,024 catalog targets. Each group
of 32 targets uses the same full observing grid and then its own
three-point exposure checks. Stock Astroplan with up to 128 targets
per group provides a larger-batch comparison.

| Directions | Stock | New scope | Larger stock batches | Accepted windows |
|---:|---:|---:|---:|---:|
| 276,672 | 2.26 s | 1.77 s | 1.67 s | 14 of 64 |
| 1,106,688 | 6.21 s | 2.41 s | 2.91 s | 39 of 256 |
| 4,426,752 | 22.94 s | 5.44 s | 9.68 s | 45 of 1,024 |

All five approaches agreed on the full altitude and azimuth arrays,
chosen time indices, window coordinates and acceptance masks. The
largest run reduced evaluations within each of the two routines from
138,274 to 4,383, including full-hit probes. Its new-scope median was
4.22× faster than the stock median. **All three catalog timings are
inconclusive.** The paired stock/control intervals were 0.929–1.091,
0.895–1.058 and 0.954–1.095. None fit entirely within [0.95, 1.05].
These are proposed follow-up observations at real SDSS quasar positions.
Their visibility at three instants does not establish a usable schedule.

## Reproduction

Run from a full checkout with Linux, Rust, a C compiler, uv and Python
3.12. The [runner](run.sh) builds both wheels, verifies the input files,
and creates the isolated [consumer](consumer/pyproject.toml). It executes
the selected, hash-checked Astroplan examples. Allow several gigabytes
for the builds and an hour or more for all comparisons on a shared host.

```bash
s=docs/benchmarks/development271
bash "$s/run.sh" original adapted medium large super
```

Pass just `medium` for a shorter run. `CPU` selects a permitted logical
CPU. `GRID_DATA` can point at a directory containing
`astroplan-scheduling.rst` and `sdss-dr7qso.dat.gz`. For a completed
run, use the directory printed at startup with the following command.

```bash
PYTHONPATH="$PWD" uv run --locked --no-sync python "$s/report.py" --fresh DIRECTORY
```

The publication used prebuilt release packages from the
[previous](https://github.com/BowangLan/rastropy/commit/6a82851f0bce49d49ed534c32e45cfafd01288b6)
and [new](https://github.com/BowangLan/rastropy/commit/31571352eb7eda4b5f813b2da2364c9a258a3507)
source trees. The [timed checkout](https://github.com/BowangLan/rastropy/commit/bf3e281cdfff4c505957daaa86cd996dadc1661f)
added the protocol and driver. Both packages used the same locked consumer.
The series consists of 23 unscored gates and 182 timing processes.
The archive stores repeated observations once and preserves individual
raster orders, traces, binary identities, elapsed times, memory and
worker SHA-256 digests.

To audit the archived series from a synced checkout, no catalog downloads
or Astroplan installation are required. Use Node.js for the selector checks.

```bash
s=docs/benchmarks/development271
PYTHONPATH="$PWD" uv run --locked --no-sync python "$s/report.py"
node "$s/check_chart.mjs"
uv run --locked --no-sync python -m checks.workflow_notes
uv run --locked --no-sync python -m pytest -q tests/test_epoch_index.py tests/test_schedule_grids.py
```

The [audit](report.py) reconstructs and checks every record, compares the
tracked input and code identities and regenerates the statistics. Use
`--raw DIRECTORY` only with the original series. Hashes can detect
changed data given a trusted reference. They cannot prove that an
experiment actually ran. The [regression tests](../../../tests/test_schedule_grids.py)
also change observations, timings and dispatch counts to check for
false acceptance. An additional consumer test runs with the Astroplan
lock in CI.
