# Observing workflows and timing plan

## Survey geometry

The [NEOWISE column guide](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html)
describes per-detection J2000 positions and exposure timestamps. Read the
first 8,192, first 65,536 and all 732,246 detections from one public
year-one Parquet part. These overlapping samples have 32, 101 and 309
distinct catalog MJDs. They measure increasing scale on one sky region.
They do not represent independent sky samples.

Use the supplied positions as ICRS directions and the recorded times as
UTC, without astrometric corrections or the timing adjustment discussed
in the catalog guide. This is a reproducible **geocentric** angular
separation at the catalog timestamp. Recovering the spacecraft pointing
or the true exposure midpoints would require additional inputs.
Compute [solar coordinates](https://docs.astropy.org/en/stable/api/astropy.coordinates.get_sun.html),
transform all source directions to GCRS at their observation times and
compute the angular distance to the Sun. Preserve file order throughout.

* A and B are separate stock Astropy processes, without Rastropy imports.
* C keeps Astropy imports and uses `accelerate_observing()` and
  `accelerate_time_scales()` together throughout the calculation.
* D uses the same scale scope and `rastropy.coordinates.get_sun`. It opens
  the observing scope after solar calculation for the remaining transform
  and separation. Like C, it uses original Astropy Time and SkyCoord classes.
* `total` includes scope entry, opening and reading the three local file
  columns, object construction, solar positions, frame transformation,
  angular separation and scope exit. `get_sun` is an internal interval that
  includes conversion of the original UTC dates to TDB. A stage cannot
  establish a speedup for the complete task.

As a control, compute solar positions at the first 8,192 photon epochs
from the [Fermi LAT weekly file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits).
Convert mission seconds on the file's two-part MJD reference to TT and
then UTC before timing. Every pair is distinct. Compare C to A and B,
including scope entry and exit. A cold EPV00 table must be reported.

## Measurement and admission

Use fresh Linux workers on one allowed logical CPU with five numerical
thread limits set to one, deterministic Python hash seed, Agg and UTC.
Verify the complete input file before each run. This primes the filesystem
cache. Imports, IERS startup and a small separate warmup occur before
measurement. Output checks and dispatch summaries occur after timing.
Peak RSS is the process high-water mark, including preparation and checks.

Run one untimed-for-scoring parity gate per implementation and then two
balanced four-arm Williams squares for NEOWISE, eight rounds. Every ordered
adjacent pair occurs twice and each implementation runs twice in each
position. For Fermi use all six permutations. Only candidate gates capture
dispatch. Every output must agree with the stock gate, including array
hashes, shape, storage flags, frames, units, time parts, selected cache keys
and warnings. Retain all fresh-worker observations, including failed
controls. A journal is created exclusively, flushed and synced after each
worker. Incomplete files are inadmissible.

For each stage take the ratio of medians A/B, A/C and where available A/D.
Resample entire paired rounds with replacement. The percentile interval
uses all 8^8 or 6^6 equally weighted draws compressed by their multiplicities.
A result clears the numerical screen only if the A/B 95% interval is wholly
within [0.95, 1.05] and the speed interval has lower endpoint at least 100.
This is a within-machine diagnostic under a round-exchangeability assumption,
with no multiple-comparison correction. None of these tasks adds votes to
the [ten-project workflow mix](../../workflow-mix.md).

## Public scheduling code

The [Astroplan tutorial](https://astroplan.readthedocs.io/en/stable/tutorials/scheduling.html)
is run from a [pinned source file](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst).
The runner checks its SHA-256 before parsing or compiling. This explicitly
executes skipped documentation prompts. It replays 74 prompt statements,
six statements from the custom scheduler listing and four separate plotting
blocks. The latter run in fresh namespaces. Other statements share one
namespace. The initial extraction matched all 84 archived source ASTs and
compilation modes. Offline bindings use the Apache Point Observatory site
and three pinned ICRS lookups. Network/cache effects remain outside scope.

The original must raise `NameError` for `prior_schedule` on line 322.
The separately labelled adaptation substitutes `prior_scheduler` on line
322 and `noon_before, noon_after` for the undefined start/end variables on
line 398. It retains the tutorial's other choices, including plotting the
earlier priority schedule and the custom scheduler's global references.

These replays test behavior only. Scheduler calls capture every slot,
observation, transition component, constraint, score array and selected
block fields. Compare final tables, observer altitude caches, warning
sequence, normalized display representations, stdout and all rendered Agg
curves. Every `show` draws and closes the figure. Astroplan iterates
a set of identity-hashed targets when choosing colors. For each figure
compare exact pixels where the label order matches. Keep every natural
order and raster digest, and independently compare plotted coordinates by
label. This leaves unmatched raster orders, vector exports, interactive
backend behavior and object addresses unresolved.

## Reproduction with uv

Run from the project root on CPython 3.12. Use an available CPU in place
of 1. The fetch command retrieves about 511 MiB including the Fermi file.
The scheduling script executes verified upstream Python code. The audit
uses local journals and needs no downloads or optional plotting packages.

```sh
uv sync --locked --extra benchmark-data --python 3.12 \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -m benchmarks.observing fetch \
  --cases medium distinct original
uv run --locked --no-sync --with numpy==2.5.5 --with astroplan==0.10.1 \
  --with matplotlib==3.10.9 python -m benchmarks.observing run --cpu 1 \
  --cases original adapted
uv run --locked --no-sync python -m benchmarks.observing run --cpu 1 \
  --cases distinct medium large super
uv run --locked --no-sync python -m benchmarks.observing audit \
  --cases original adapted distinct medium large super
```

The runner lives in [benchmarks/observing.py](../../../benchmarks/observing.py)
with [tutorial extraction](../../../benchmarks/observing_schedule.py)
and [journal tests](../../../tests/test_observing_benchmark.py).
The earliest tutorial check used an independently installed Astroplan
environment and the [three-arm runner at 8028f38](https://github.com/BowangLan/rastropy/tree/8028f38a09b855efb91199e7bd2e5f608026c959).
Keep those [initial journals](initial/) separate from the four-arm runner.
