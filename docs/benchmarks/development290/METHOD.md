# Parallel first-pass celestial mappings

## Question and baselines

Can parallel projection reduce the runtime of the complete
[Reproject mosaicking guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
on the eight 2MASS exposures of M17? Retain the same [input
identities](../development269/inputs.json), [scientific observer](../../../benchmarks/m17.py)
and [timing boundaries](../development286/METHOD.md). Separately test
the first mapping, its repeat, the sum of both, and the application
of each detector solution without a cache. Only the complete eight-tile
guide has weight in the [project selection](../../workflow-mix.md).

Use one Linux runner per size and one optimized release wheel per job.
All configurations see the same first four available logical CPUs,
or the available two or three on a smaller host. Require at least two.
Set BLAS, OpenMP, NumExpr and Rayon thread counts to one. Permit parallel
WCS computations only through the scope's own task selection. Compare
four arms in fresh interpreters.

* Stock and control use unmodified Astropy 7.2.4 and Reproject 0.21.0.
  Neither may import Rastropy.
* Serial uses `accelerate_pixel_mappings(workers=1)`. This isolates
  parallel execution within the same binary and retains the previous
  serial algorithm. It does not recreate the older publication environment.
* Parallel uses the default configuration. It partitions only on complete
  tile boundaries, schedules at most four tasks and respects the common
  CPU affinity. Report assigned partitions separately from CPU time.
  The executor may use fewer threads. No CPU time or hardware advantage
  should be inferred from wall speed alone.

For the mosaic and direct pair, enable Reproject bindings and one
256 MiB cache per scope. Changing detectors uses the public Astropy
function without retention. Neither optimized arm may skip the original
roundtrip checks. All workers retain the same frozen guide inputs
and consume the same installed packages. Internal imports, process
startup, acquisition, validation and preparation of the temporary
Astropy cache are excluded. The mosaic clock includes scope setup and
teardown, reads, coadds and any plots. The two mapping tests time calls
within a fresh scope. Each call includes worker setup and shutdown.

| Size | Tiles | Output shape | Positions for all detectors | Coadds |
|---|---:|---|---:|---:|
| Medium | 2 | 1,995 × 514 | 2,050,860 | 2 |
| Large | 4 | 2,201 × 943 | 8,302,172 | 2 |
| Super | 8 | 2,201 × 1,800 | 31,694,400 | 3 |

The smaller cuts share input files and use the [same two-coadd
experiment](../development285/METHOD.md) as before. The super cut
executes the original selected tutorial, including PNG, SVG and PDF
rendering. Downloads use digests. Recorded service responses replace
network activity during the guide. No network speed claim follows.

## Acceptance and reporting

Require the same observations as the first stock visit in every
process. Compare arrays and coverage, headers, plot bytes, statement
observations, output, warnings and recorded requests as captured by
the original observer. Check all mapping input and output digests,
array layout and shared storage. Require one new projection per tile
in the mosaic plus the expected cache hits on later passes. The
uncached comparison must project every detector with zero retained
bytes. Reject unexpected delegation, lost restoration or changes to
worker configuration. The parallel arm must distribute at least one
mosaic map and every complete detector grid. Preserve partial records
and stop a failing job. No speed credit for a failure.

Use an unscored round of four visits followed by two balanced four-round
blocks with [seed 2752026](../development275/schedule.py). Record elapsed
and process CPU time, cumulative peak RSS, cache peak and dispatch counts.
Report median paired wall-time ratios. Use 10,000 bootstrap resamples
of whole rounds with seed 2852026 and a percentile 95% interval. A stock
versus control interval outside [0.95, 1.05] makes the corresponding
row inconclusive. A gain needs a median above 1.05 and lower endpoint
above 1. A regression needs a median below 0.95 and upper endpoint
below 1. A 100× result requires a lower endpoint of at least 100.
Otherwise retain an inconclusive decision. Intervals assume exchangeable
rounds within a job. They exclude uncertainty between hosts. Do not
pool measurements, count repeated mappings as new projects or use
the component clocks in place of the complete guide.

Run `bash docs/benchmarks/development290/measure.sh medium "$(mktemp -d)"`
from a clean checkout. Replace `medium` with `large` or `super` using
a new directory for each job.
