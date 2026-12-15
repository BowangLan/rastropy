# Lunar illumination at recorded NEOWISE times

How much of the lunar disk was illuminated at each catalog timestamp,
as seen from the center of the Earth? We timed the call to
[Astroplan](https://astroplan.readthedocs.io/en/latest/_modules/astroplan/moon.html)
from reading a local Parquet column to returning one fraction per row.
The 732,246 detections in this file came from just 309 recorded MJDs.
The [Rust index](../../../rust/src/epoch_rows.rs) lets Astropy compute
the light-travel-time correction once per distinct observation without
rounding the time or dropping any returned rows.

[Timing table](REPORT.md) · [Interactive comparison](results.html) ·
[Protocol](METHOD.md) · [All 150 worker records](measurements.json)

## What the timings support

| Rows | Astropy | Existing imports | Local functions | NumPy grouped control |
|---:|---:|---:|---:|---:|
| 8,192 | 5.005 s | 54.5 ms | 55.8 ms | 40.0 ms |
| 65,536 | 40.269 s | 293.5 ms | 186.7 ms | 85.9 ms |
| 732,246 | 482.140 s | 2.630 s | 928.9 ms | 399.4 ms |

* With existing imports, `accelerate_observing` plus `accelerate_time_scales`
  measured **137.2×** and **183.3×** on the larger two inputs. The
  lower endpoints of the paired 95% intervals were 123.6× and 161.5×.
* Substituting Rastropy's two coordinate functions in Astroplan and
  retaining the time scope measured **215.7×** and **519.1×**. The
  lower endpoints were 178.9× and 485.8×. Both stock-control intervals
  stayed inside the required band. On the smallest cut the two stock
  arms varied too much to support a timing verdict.
* On the full partition the peak resident sizes were 524.0 MiB for
  stock, 567.9 MiB for the existing-import scope and 281.5 MiB for the
  local functions. The local route computes the entire geocentric
  coordinate transform on the compact dates. The scope retains the
  original full-length frame transformation.
* **NumPy grouping was fastest on this input.** If the only required
  output is the illumination fraction for each raw MJD, constructing
  a shorter clock from `np.unique` and applying its inverse indices
  can avoid more work. This changes the clock and the returned array's
  ownership. Its results cannot establish drop-in parity. The comparison
  measures how much work each algorithm avoids. It does not
  isolate the effect of the implementation language.

These are ten fresh workers per arm per tier on one shared Linux
machine. The larger two cuts of one field passed the
[predeclared rule](METHOD.md) on the [timed revision](https://github.com/BowangLan/rastropy/commit/039b03442d3bc252c6455f070977da5c3b092836).
The samples overlap. Measurements do not apply to independent dates or
to the complete Astroplan scheduler. They do not increase the
[ten-project count](../../workflow-mix.md). See the
[IRSA timing caveat](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/faq.html)
before using the recorded MJDs for other science. This test leaves the
approximate catalog times unchanged and does not model the spacecraft.

## What was verified

The two stock workers and both accelerated methods agreed on all
recorded observations at each size, including the fraction bytes,
array layout, flags, clock metadata, time-scale caches, Julian date
parts and empty warning lists. NumPy produced the same fraction bytes.
Each process completed a separate 512-row warmup. A shared clock,
ephemeris cache or previous output never crosses worker boundaries.
The [contract](../../bodies.md) explains the conditional proof for the
light-time solver, the direct route and the unproved assumptions.
There is no general proof of complete Astropy state equivalence.

All 150 planned workers finished without replacement. The driver ran
in segments, verifying completed files before continuing. The release
wheel's SHA-256 was
`7e0905983fb6d14f5d284ad9b3a37cdc42d433e6d0c21df09a058f648043aed2`.
The [native module](../../../rust/src/epoch_rows.rs) was unchanged from
the preceding WCS study. The new dispatch is in the
[body adapter](../../../src/rastropy/_bodies.py) and
[observing scope](../../../src/rastropy/_observing.py). The
[archive](measurements.json) stores observations once per distinct
state and includes each original worker's digest. Its SHA-256 is
`44fca6fa04262435f0ab523bf1c66b298c2cd8dfb44078b656158d2865334440`.

To audit the published records offline from an existing synced
checkout, run the following with Python 3.12 and Node.js.

```sh
s=docs/benchmarks/development270
uv run --offline --locked --no-sync python "$s/report.py"
PYTHONPATH="$PWD" uv run --offline --locked --no-sync python "$s/check_consumers.py"
node "$s/check_chart.mjs"
uv run --offline --locked --no-sync python -m pytest -q tests/test_body_epochs.py tests/test_lunar_records.py
```

The [independent checker](report.py) verifies the registered order,
input and dependency identities, reconstructs every worker to check
its digest and regenerates both presentations. It also supports
`--raw DIRECTORY` against the original three worker directories for
this recorded series. The [runner](run.sh) generates fresh records
with their own platform and revision identities. It writes a separate
`REPORT.md` to the printed run directory. To check that run again use
`uv run --locked --no-sync python "$s/report.py" --summarize-run DIRECTORY`.
Each selected tier requires all 50 workers. See the
[reproduction instructions](METHOD.md#reproduce-with-uv). The
[fault injection tests](../../../tests/test_lunar_records.py) cover
observation drift, timings, routing and threshold behavior.

## Compatibility with the scheduler and upstream tests

The [scheduling journals](consumer-checks/summary.json) cover two stock
processes and one process using only the observing scope for each case.
The original tutorial stopped at line 322 with the same `NameError` for
`prior_schedule` after 45 steps. The [two name corrections](../development262/METHOD.md)
allowed 84 steps to run. All ten schedules, 1,808 constraint evaluations,
nine score arrays, 526 cache entries, tables, warnings and plotted
curves matched in this adaptation. Six of its eight plots matched a
stock raster. The other two used different target orders. Pixel equality
remains conditional on target order. These are offline compatibility
checks with fixed site and name lookups. No scheduler time is claimed.

The [upstream runner](../development262/upstream.py) exercised the
observing scope separately. Ordered outcomes matched across the seven
Astroplan modules (86 passed) and six Astropy coordinate modules (137
passed, three skipped, one expected failure, 30 deselected). The event
hook records the expected failure as a skipped call. The Astroplan
scope recorded 28 full and 81 partial reuses of `moon98`. The scripts
check these events separately from the geocentric benchmark dispatch.

To repeat these checks after the release sync described in the
[observing instructions](../development262/METHOD.md#reproduction-with-uv),
use a free core in place of 1. The fetch retrieves the pinned tutorial.

```bash
uv run --locked --no-sync python -m benchmarks.observing fetch --cases original
export MPLBACKEND=Agg PYTHONHASHSEED=0 TZ=UTC SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
dest=$(mktemp -d)
py=(taskset -c 1 uv run --locked --no-sync --with numpy==2.5.5
    --with astroplan==0.10.1 --with matplotlib==3.10.9 python -B)
"${py[@]}" -m benchmarks.observing run --cases original adapted --cpu 1 --output "$dest"
for suite in astroplan astropy; do
  for mode in stock scope; do
    "${py[@]}" docs/benchmarks/development262/upstream.py "$suite" "$mode" "$dest/$suite-$mode.json"
  done
done
```
