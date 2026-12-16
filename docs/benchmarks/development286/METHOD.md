# First-call projections on M17

Use the same public [Reproject example](https://docs.astropy.org/projects/reproject/en/stable/mosaicking.html),
[source selection and pinned 2MASS files](../development269/README.md)
and [observer](../development285/run.py) as the earlier study. The purpose
is to isolate what happens on grids without prior answers. Keep all
reverse checks enabled where the example uses them. A repeated map
and a first map answer different performance questions.

## Before timing

Build two release wheels with uv and locked Rust dependencies. The
previous revision is `5c43ce132953e2b4869623c49e925da6426c9a9f`. Compare
the unchanged cache implementation and lockfiles. The Python 3.12.16
consumer uses the [original lock](../development269/consumer/uv.lock).
Run one logical CPU, one numerical library thread, fixed RNG seeds and
no network in the example. Two independent controls use unmodified
Astropy and never import Rastropy. Each arm gets a new interpreter,
even within a round. Preserve the Git revision, download digests,
observer, schedule, package versions and extension hashes.

## Timed observations

1. **Mosaic.** Use both reuse scopes with a 256 MiB budget each. The
   previous implementation computes every miss through Astropy. The
   new implementation uses tiled projection on every first map.
   Start at scope entry. Include FITS reads, grid construction, coadds,
   plots where present and scope teardown. Omit downloads, imports,
   preparation of the temporary input cache, observations and validation.
   Medium and large use two and four tiles and two coadds. Only the
   original eight-tile guide with all three coadds and three plots has
   project weight.
2. **Direct pair.** Use a fresh 256 MiB scope. Map the entire output
   grid to the first detector twice using Astropy's public function.
   Record the first and second calls and their sum. Omit scope setup,
   grid construction, input checks and output observation.
3. **Different detectors.** Again start fresh. Map every output position
   to each detector once, including off-chip coordinates. Use the public
   function directly, without interpolation, a reverse check or a cache.
   Disable the cache explicitly in both optimized builds. The earlier
   scope then delegates. Require a new projection per detector in the
   current arm, zero hits and zero retained bytes. Sum the wall times of
   the individual calls. Input preparation, setup, hashing and dropping
   the outputs between calls are outside this clock.

| Cut | Output grid | Detectors | Coordinate pairs in changing-detector test |
|---|---|---:|---:|
| Medium | 1995 × 514 | 2 | 2,050,860 |
| Large | 2201 × 943 | 4 | 8,302,172 |
| Super | 2201 × 1800 | 8 | 31,694,400 |

The cuts overlap. None of the component timings add project votes.
Peak RSS is cumulative through the respective observer, including
imports and earlier tasks in the worker. It cannot isolate a single
kernel's allocations.

## Gates and analysis

Require exact observed equality with the first stock worker in each job.
Use the [same scientific checks](../development285/METHOD.md) on the
mosaic and direct pair. For the changing detectors require identical
input digests before and after every call, no warnings, read-only
strided float64 views over one writable owned C-order matrix, exact
offsets and a full matrix SHA-256 for each detector. Require distinct
matrices and require the first to match the separate direct mapping.
Retain a warmup of all arms followed by two balanced four-round blocks
from the [existing schedule](../development275/schedule.py). Exclude
only warmup from time estimates. No optional stopping or outlier removal.

For each case take the median of eight paired elapsed-time ratios. Use
the [previous estimator](../development285/analysis.py) with 10,000
bootstrap resamples of whole rounds and percentile bounds at 2.5% and
97.5%. Require stock/control bounds inside [0.95, 1.05]. If unstable,
withhold an improvement or regression verdict. Otherwise require median
above 1.05 and lower bound above one for an improvement. Require median
below 0.95 and upper bound below one for regression. The rest are
inconclusive. A qualifying gain requires a lower bound at least 100 on
the full guide under a stable control. Intervals describe one host
and assume exchangeable rounds. Do not pool jobs or compare absolute
durations between hosts.

## Repeat

Run at the measured revision from a clean full Git clone with uv, Rust,
unzip and a C compiler. A local `M17_INPUTS` directory may be supplied.
The driver checks the hashes before using it.

```sh
out=$(mktemp -d)
for tier in medium large super
do
  bash docs/benchmarks/development286/measure.sh "$out" "$tier"
done
```
