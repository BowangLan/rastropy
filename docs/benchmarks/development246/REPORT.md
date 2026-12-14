# Sigma-clipped statistics for ZTF light curves

Starting from a public ZTF DR24 Parquet shard, the Astropy table
calculation took **110.59 s** and Rastropy took **3.45 s** at the
median. The 32.07× speedup has a paired 95% interval of 28.34–35.31×.
The output matched for all 47,319 retained light curves, including
the 17,100 candidates. No file-to-candidates comparison met the
100× target.

| Data read | Retained visits | File to candidates | Filtered visits to candidates | Grouped statistics only |
|---|---:|---:|---:|---:|
| 404,066 visits | 98,097 | 9.00× † | 103.74× † | 422.42× † |
| 2,426,783 visits | 537,317 | 32.67× | **205.41×** | **488.57×** |
| 18,700,759 visits | 7,473,627 | 32.07× | 76.14× | **489.16×** |

Bold ratios passed both the lower confidence limit of 100× and the
repeated-Astropy control interval of 0.95–1.05. † The two equivalent
Astropy runs on the smallest case drifted outside the allowed interval.
Those results are inconclusive. Each column covers part or all of the
same job. The three sizes are nested. These measurements add no votes
to the [ten-project workflow target](COVERAGE.md).

[Timings, controls and memory](METRICS.md) · [Interactive comparison](timings.html) ·
[Raw calls](raw/measure.jsonl) · [Audit](AUDIT.json) · [Parity limits](PROOF.md) ·
[Replay with uv](REPRODUCE.md)

## Use the library

For the measured CPython 3.12 configuration on Linux x86-64 with
glibc 2.38 or newer, install the wheel in a separate environment
from the repository root.

```bash
uv venv --python 3.12 .venv-ztf
uv pip install --python .venv-ztf/bin/python \
  docs/benchmarks/development246/*.whl \
  'astropy==7.2.4' 'numpy==2.5.5' 'scipy==1.18.1'
```

Use this calculation when `visits` is an existing Astropy Table with
one `objectid` and one `mag` per usable visit. The benchmark first
retains only objects with 100 or more usable observations.

```python
import numpy as np
from astropy.stats import sigma_clipped_stats
from rastropy import accelerate_tables


def variability(visits):
    with accelerate_tables(aggregate=True):
        grouped = visits[["objectid", "mag"]].group_by("objectid")
        catalog = grouped.groups.aggregate(sigma_clipped_stats)
    return catalog[catalog["mag"][:, 2] >= np.float32(0.10)]
```

The output magnitude column holds the clipped mean, median and population
standard deviation. For an already grouped table, use
`with accelerate_tables(columns=True):` around
`grouped["mag"].groups.aggregate(sigma_clipped_stats)` to compute only
that column. Alternatively, `from rastropy.table import Table` gives
local tables the accelerated table-group method without a scope.
[The guide](../../grouped-statistics.md#sigma-clipped-statistics) includes
runnable data and exact restrictions.

## What changed

Astropy calls the default statistical function once per group, creating
a Column slice each time. The [Rust implementation](../../../rust/src/grouped_clip.rs)
works on a column and a vector of group boundaries. It reuses two compact
buffers for the current group, preserving the order of surviving visits
and the rounding behavior of each supported precision. It computes new
bounds up to five times, then summarizes the final survivors.
[The adapter](../../../src/rastropy/table/grouped.py) retains the Astropy
table and column construction and delegates unsupported data. The
[optional scope](../../../src/rastropy/_table_scope.py) lets existing class
imports use these implementations. Importing Rastropy alone leaves
Astropy's methods unchanged.

## The cost of starting at the file

The largest grouped calculation fell from 101.58 s to 0.208 s.
Starting with filtered observations, constructing and grouping the
table, calculating the statistics and selecting candidates took 1.43 s.
Including file access and filtering brought the total to 3.45 s.

For the full input a 100× budget would be 1.106 s. Reading and
filtering alone took 2.274 s at the median with the Rust table path.
Holding that preparation time fixed, even zero time for all subsequent
work would limit the serial speedup to 48.64×. The next useful
optimization for this job is to reduce the cost of decoding nested
photometry and constructing a long visit table. A faster clipping
primitive alone cannot meet the file target. Medians of separate stages
need not sum to the median total.

## Why clipping order matters

For [ZTF object 201112100002599](raw/counterexample.json), the ninth
usable visit is exactly on the final upper bound, 18.242286682128906
mag. The default per-source Astropy call and Rust include it.
Stacking equal-length light curves and passing `axis=1` to Astropy
excludes that visit. The standard deviation changes from 0.05166 to
0.04987 mag. This would flip selection at 0.05 mag.

Across the full data the axis-wise version changed at least one output
bit for 20,221 sources. It happened to preserve the 0.10 mag candidate
selection. This is why the [test](test_observed.py) and the [independent
survey comparison](transitions.py) check the individual statistics and
clipping decisions. The matrix option was excluded as an equivalent
timing baseline.

## Verification

All 96 timed calls and 12 warmups matched the applicable independent
reference observations. The independent data reader and the instrumented
Astropy class agreed with the Rust trace on 125,029 clipping passes.
The [proof notes](PROOF.md) distinguish 19 machine-checked local
obligations from numerical assumptions and empirical checks.

* [Full suite](raw/complete.log) with 17,990 passes, 389 passing subtests,
  two skips and 11 warnings. The two CCDProc modules missing from the base
  environment ran in the [separate 772-test suite](raw/consumer.log).
* [204 Rust tests](raw/rust.log), [4,424 focused checks](raw/focus.log)
  and [960 binary qualification checks](raw/qualify.log).
* [Upstream Astropy](raw/upstream.log) with 629 passes, two skips and
  one expected failure in each mode. Scoped and original runs agreed.
* [266 study checks](raw/audit.log) covering negative controls for the
  verifier and the observed tie. These suites overlap and should not be
  added together.
* [Independent rebuild](raw/rebuild.json) with 71 identical package
  payloads. The [timing plan](design.md) and
  [80 input hashes](raw/plan.sha256) were frozen before timing.

The first chart test expected an old batched-method label, and a
sentence in the frozen Markdown generator named the earlier MAD callback.
[The reporting step](render.py) corrects the caption and checks the
actual table and column labels in all nine views. Results, timing code,
verifier and pre-measurement inputs remain unchanged. Use
[reproduce.sh](reproduce.sh) for a fresh run.
