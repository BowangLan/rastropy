# Variability screening in masked ZTF light curves

Across three sizes the Rust and Astropy programs agreed on every
recorded observation. **No size established a 100× end-to-end gain.**
The independent Astropy controls were too variable for a speed decision
under the [prespecified method](METHOD.md). Keep the observed ratios
separate from claims about repeatability.

| Retained visits | Sources selected | Stock median | Scoped median | Observed ratio |
|---:|---:|---:|---:|---:|
| 79,349 | 517 | 5.81 s | 1.03 s | 5.62× |
| 359,256 | 2,679 | 33.40 s | 1.31 s | 25.49× |
| 2,065,706 | 14,367 | 159.91 s | 2.63 s | 60.80× |

The [report](REPORT.md) includes all three timing intervals, the second
stock run, bootstrap results, CPU time and memory. Open the
[interactive chart](results.html) locally to inspect each interval.
All three cuts of the same tile overlap. This example adds no votes
to the [public project mix](../../workflow-mix.md).

## What the timing covers

Each job makes an Astropy table from a local DR24 Parquet file, groups
its visits, estimates scatter three ways and selects candidate sources.
The tested revision was
[0cca652](https://github.com/BowangLan/rastropy/commit/0cca65223734c444aef3a16bd7525cab6d3a47a5).
The [plan](jobs/plan.json) records the binary and source identities.
Each tier ran one initial correctness round and nine measured rounds.
Both Astropy processes and the Rastropy process in each round were new.
Every accelerated process reported one Rust grouping and three Rust
reductions. There were no warnings.

The largest run illustrates why the clock matters. On a loaded table,
the median for grouping through selection was 0.427 s with the scope
active. The median across the nine individual setup times was 2.076 s.
That interval includes entering the scope, loading, filtering and building
the table. Even zero-cost processing afterward would leave this setup
above the 1.599 s budget implied by the stock median. This bound holds
for those recorded inputs and times only. Medians for different parts
of the calculation need not sum to the total median.

The benchmark ran on a shared Linux machine. Work on other CPUs,
including compilation and correctness tests during the first two tiers,
could affect frequency, memory bandwidth and scheduling. CPU affinity
and single-thread settings do not isolate the entire host. No run was
dropped, repeated or substituted. The interval for the ratio of the two
stock arms crosses at least one limit in every comparison.

## Trying the operation

For an already loaded Astropy table with an integer `objectid` key and
a floating `mag` column, use the original callbacks. Masked positions
stay in the original visit sequence.

```python
import numpy as np
from astropy.stats import mad_std, sigma_clipped_stats
from rastropy import accelerate_tables

with accelerate_tables(aggregate=True):
    groups = visits[["objectid", "mag"]].group_by("objectid").groups
    raw = groups.aggregate(np.std)
    robust = groups.aggregate(mad_std)
    clipped = groups.aggregate(sigma_clipped_stats)
```

The [complete FITS example](../../../examples/visit_scatter.py)
can also run unmodified with the [launcher](../../scripts.md#variability-in-a-fits-catalog).
The [FITS study](FITS.md) checks a subsequent extension for quiet NaNs
behind a mask. A separate, untimed Astropy replay matched all five
statistics for every one of the 195,600 eligible sources in the tile.
The [proof notes](PROOF.md) separate algorithmic invariants, runtime
assumptions, differential checks and unresolved parity questions.

## Inspect the raw results

The [medium](jobs/medium.jsonl), [large](jobs/large.jsonl) and
[super](jobs/super.jsonl) files retain all 90 records, including the
unscored round. The following offline checks require the locked
environment from the [method](METHOD.md#reproduction) and Node.js.
They do not require the survey file.

```sh
study=docs/benchmarks/development273
(cd "$study/jobs" && sha256sum -c SHA256SUMS)
PYTHONPATH="$PWD" uv run --no-sync --locked python "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
```

To summarize a new measurement series, run
`PYTHONPATH="$PWD" uv run --no-sync --locked python "$study/report.py" --jobs "$d/jobs"`
from the checkout used to run the driver. The published control rule
also applies to new measurements. The offline checks detect drift and
internal inconsistency. They cannot authenticate a host or provide a
proof that an arbitrary timings file was measured honestly.
