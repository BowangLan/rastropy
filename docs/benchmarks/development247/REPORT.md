# Grouping ZTF observations and choosing the latest visit

On [IRSA's ZTF DR24 light curves](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/),
the complete variability calculation took **106.22 s with Astropy and
2.71 s with Rastropy**. The 39.14× speedup has a paired 95% interval of
32.76–41.81×. Starting with filtered observations already in memory,
the calculation took **103.82 s and 0.708 s**, a speedup of **146.74×**
(114.44–161.72×). The latter is the only comparison that met both
predefined 100× conditions.

[Timings and controls](METRICS.md) · [Interactive comparison](timings.html) ·
[Validation and limits](PROOF.md) · [Replay with uv](REPRODUCE.md) ·
[Machine-readable audit](AUDIT.json) · [Raw observations](raw/measure.jsonl)

## Using the wheel

For CPython 3.12 on Linux x86-64 with glibc 2.38 or newer, run from
the repository root. The measured wheel and the previous study both
use development version 0.13.0. The path and [binary identities](AUDIT.json)
distinguish them. Other platforms can build the supplied Rust source,
but a different binary or environment can have different dispatch.

```bash
uv venv --python 3.12 .venv-ztf
uv pip install --python .venv-ztf/bin/python \
  docs/benchmarks/development247/*.whl \
  'astropy==7.2.4' 'numpy==2.5.5' 'scipy==1.18.1'
```

The input below is an ordinary Astropy Table with columns `objectid`
and `mag`, one row per good visit. The benchmark first retains sources
with at least 100 such visits. Use the function on an already
filtered table with each object's rows in chronological order.

```python
import numpy as np
from astropy.stats import sigma_clipped_stats
from rastropy import accelerate_tables
from rastropy.table import unique


def summarize(visits):
    with accelerate_tables(aggregate=True):
        grouped = visits.group_by("objectid")
        catalog = grouped.groups.aggregate(sigma_clipped_stats)
        candidates = catalog[catalog["mag"][:, 2] >= np.float32(0.10)]
    latest = unique(visits, keys="objectid", keep="last")
    return catalog, candidates, latest
```

The three entries of `catalog["mag"]` per object are the clipped mean,
median and population standard deviation. The cut on scatter and the
minimum count are benchmark choices. A selected source is a candidate
for inspection, without an astrophysical classification. The
[Astropy unique contract](https://docs.astropy.org/en/stable/api/astropy.table.unique.html)
uses input order. We [checked](raw/stress.json) strictly increasing
HMJD within each of the 899,259 input records. Sort by time first if
using other observations without that guarantee. Astropy keeps the
original imports and types in the scope. The shortcut that materializes
only the surviving rows requires the Rastropy `unique` import.

## What changed

[The Rust code](../../../rust/src/table_runs.rs) detects consecutive
runs of each integer identifier. It sorts run representatives, merges
separated runs of the same ID into one group and copies whole spans
to the output. A stable row permutation handles shuffled or multiple
keys. [The Python integration](../../../src/rastropy/table/__init__.py)
uses Astropy's table and column constructors for metadata. For unique
selection it computes surviving source positions before constructing
the output. See [the supported domain](../../table.md#copying-grouped-rows)
and the [earlier clipped reduction](../development246/REPORT.md).

## Timings

| Raw visits | Retained visits | From file | From filtered visits | Group only | Latest per source |
|---|---:|---:|---:|---:|---:|
| 404,066 | 98,097 | 8.61× | 89.59× | 26.03× † | 43.29× † |
| 2,426,783 | 537,317 | 34.13× | 248.46× | 55.00× † | 107.23× † |
| 18,700,759 | 7,473,627 | 39.14× | **146.74×** | 28.62× † | 356.74× |

Eight balanced rounds per size on one CPU, one warmup per role, with
a repeated Astropy control. The prefixes are nested. File includes
local Parquet decoding and quality filtering. From filtered visits
includes ID expansion, table creation, grouping, reduction, selection
and context entry and exit. Group only is inside both windows. Latest
is a separate timed task using the already constructed table.

† The two equivalent Astropy medians differed enough to make the
direction inconclusive by the [frozen rule](design.md). For a 100×
pass the lower ratio limit must reach 100 and the entire control
interval must stay within 0.95–1.05. For example, the full-shard
last-visit task fell from 7.408 s to 20.77 ms, but the upper control
limit was 1.060. The large filtered task had a control interval of
0.910–1.064. Neither qualifies. Reported intervals use 10,000 joint
round resamples on this host and do not account for multiple testing.

On the full shard a 100× end-to-end result would allow **1.062 s**.
Reading and filtering alone took a median **2.049 s**. Holding that
stage fixed gives a conditional ceiling of **51.83×**, even at zero
cost for the entire remainder. A separate route that streams 16,384
records at a time and aggregates one column took 2.543 s overall.
It changes two factors, so its result cannot isolate either change.

## Memory at 7,473,627 retained rows

Each cell shows the process high-water mark in MiB before and after
one operation in its own fresh process. All six calls used the same
input bytes. Inputs and outputs were checked against the independent
reference. These are Linux RSS observations, including imports,
allocators and resident input pages. They have no repeated-run interval.

| Operation | Astropy | Previous wheel | Current wheel |
|---|---:|---:|---:|
| Group by object ID | 142.7 → 442.1 | 147.8 → 439.2 | 147.9 → 240.6 |
| Keep last visit | 142.7 → 442.1 | 148.0 → 434.0 | 148.0 → 151.7 |

[Memory samples](raw/rss.jsonl) · [Method](memory.py) ·
[Previous wheel study](../development246/REPORT.md)

## Validation and scope

All 96 measured variability calculations and 96 last-visit calls,
plus warmups, matched the independent Astropy process on recorded
outputs and state. The full shard yielded **47,319 sources and
17,100 candidates**. All reporting and control checks ran on the
archived observations. The [proof notes](PROOF.md) separate arithmetic
lemmas, conditional arguments, finite checks and unresolved cases.

| Evidence | Outcome |
|---|---|
| [Installed wheel](raw/complete.log) | 18,218 passed, 389 subtests passed, 2 skipped, 11 warnings |
| [Separate CCDProc environment](raw/consumer.log) | 772 passed, including the two skipped modules |
| [Astropy tests with and without scope](raw/upstream.log) | 629 passed, 2 skipped and 1 expected failure per run |
| [Rust](raw/finalrust.log) and [solver](raw/proof.json) | 207 tests passed, 25 local properties checked |
| [Verifier controls](raw/audit.log) | 307 passed |
| [Wheel rebuilt from source distribution](raw/rebuild.json) | 71 package files identical |
| [New uv environment](raw/clean.log) | Example, all three keep modes and reduction matched |

The [workflow panel](../../workflow-mix.md) uses ten public projects
as a reproducible proxy. The [Astropy paper](https://arxiv.org/abs/2206.14220)
describes the ecosystem and the [source study](../development229/SURVEY.md)
identifies recurring calls. Neither establishes a population distribution
of astronomers' tasks. On the [107 sampled names](raw/recurrence.json),
90 resolve to the same Astropy object and 17 resolve to different
objects. The names account for 2,581 of 2,848 direct sites. The 214
selected comparisons exercise examples in two modes. They cannot
quantify native execution or the 80–90% implementation goal.

No additional project qualifies through these two survey tasks.
The [project ledger](../../workflow-replay/execution-status.json)
still records **0 of 10** qualifying full-project speedups, with a
target of 9. The library remains a partial accelerator with Astropy
fallbacks.
