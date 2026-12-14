# Biweight statistics on survey catalogs and CCD images

**Study 256 · Rastropy 0.13.0 · Astropy 7.2.4 · 14 December 2026**

The largest ZTF catalog took **366.79 s in stock Astropy and 6.67 s with
the original classes in a Rastropy scope**. That is 55.0× including local
Parquet input, filtering, grouping and selection. The two grouped
callbacks alone measured 143.2×. The alternative packed API finished in
3.19 s, changing how the program reads and stores the visits.

**No comparison passed the predefined 100× screen.** At every size the
interval comparing two runs of stock Astropy extended outside [0.95, 1.05].
That leaves the strict claim unverified even where the estimated speedup
exceeded 100×. There are no new qualifying project votes. The engineering
target remains **0 of 10 qualified, 9 required**.

[All timings and peak memory](METRICS.md) · [Interactive comparison](timings.html) ·
[Protocol](design.md) · [Parity argument](PROOF.md) · [Reproduction](REPRODUCE.md) ·
[Raw timings](raw/measure/workers.jsonl) · [Audit](AUDIT.json)

## Use it

For an existing Astropy table with numeric `mag` values, use the original
default functions inside a scope. Place the context around a synchronous
region on the main thread. Previously imported table and function names
can remain in place for this example.

```python
from astropy.stats import biweight_location, biweight_scale
from rastropy import accelerate_tables

def summarize(visits):
    with accelerate_tables(aggregate=True):
        grouped = visits["objectid", "mag"].group_by("objectid")
        center = grouped.groups.aggregate(biweight_location)
        scatter = grouped.groups.aggregate(biweight_scale)
        selected = scatter[scatter["mag"] >= 0.10]
    return center, scatter, selected
```

The measured recipe builds the two-column table directly. To use a local
table instead, import `Table` from `rastropy.table` and omit the scope.
For array work, use `rastropy.stats.biweight_location`,
`biweight_midvariance` and `biweight_scale` with `axis=`. The new
`accelerate_biweight()` context also routes eligible top-level Astropy
array calls and the already imported Photutils background bindings.
[Supported arrays and fallback](../../robust-statistics.md#batches) and
[grouped statistics](../../grouped-statistics.md#biweight-estimators)
describe the limitations. This build depends on Astropy for classes and
delegated behavior. Its optional scopes temporarily replace bindings.

## Grouped source histories

[IRSA's DR24 data](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
supply the observations. We designed a variability screen with at least
20 quality visits and a scatter cut of 0.10 mag. Its thresholds are
benchmark choices. The [Astropy group API](https://docs.astropy.org/en/stable/table/operations.html)
allows the two estimators to run on each object's visits. The Rust batch
path avoids constructing and invoking a separate Python reducer for each
object. A single unsupported group can make an entire column defer.

| Retained visits | Sources | Selected | Stock | Scoped | Whole ratio and 95% interval | Callbacks only |
|---:|---:|---:|---:|---:|---:|---:|
| 286,093 | 5,138 | 2,822 | 9.851 s | 0.965 s | 10.2× [8.7, 11.7] | 238.5× |
| 1,633,407 | 28,089 | 15,356 | 51.165 s | 1.387 s | 36.9× [31.1, 46.1] | 284.8× |
| 13,950,584 | 195,600 | 113,110 | 366.788 s | 6.665 s | 55.0× [46.1, 65.6] | 143.2× |

These are overlapping prefixes of one 899,259-record file with 18,700,759
raw visits. The largest scoped run's median read and quality selection
stage took 3.25 s. Grouping and table construction took another 0.90 s.
The two callbacks together took 2.43 s. Even eliminating the callbacks
entirely would leave the sum of those first two medians above the 3.67 s
budget for a 100× improvement. Medians of stages do not sum exactly.

The local Table subclass measured **13.6×, 37.5× and 50.1×** end to end.
Using `read_lightcurves` and two packed reductions measured **102.9×,
157.2× and 115.1×**. The largest packed interval was [85.7, 127.6].
The largest peak process memory was 1,282 MiB for stock A, 1,124 MiB
for C and 387 MiB for D, including imports and verification. The packed
interface bypasses the expanded visit table. Its outputs agree, but its
intermediate states differ. Neither alternative counts as an unchanged
original-class workflow.

## Image backgrounds

The [Photutils guide](https://docs.astropy.org/projects/photutils/en/stable/user_guide/background.html)
discusses robust background estimators. The direct estimators used
Rust in admission on the [Palomar detector image](https://doi.org/10.5281/zenodo.3254683).
For the complete map, Photutils 3.1.1 used its own compiled box statistics
in every arm. No application change is justified by these map results.

| Pixels | Boxes | File through both estimators | Complete Background2D maps |
|---:|---:|---:|---:|
| 512 × 512 | 256 | 2.54× [2.04, 3.24] | 1.02× [0.90, 1.16] |
| 2048 × 1024 | 2,048 | 3.38× [3.14, 3.95] | 1.04× [0.94, 1.14] |
| 4096 × 2048 | 8,192 | 4.44× [4.16, 4.84] | 0.99× [0.91, 1.10] |

The largest direct box comparison is inconclusive under the direction
rule because the stock/stock median was 1.117. All intervals above come
from resampling the five catalog or six CCD rounds, preserving matched
runs. They describe this VM and have limited precision. The file cache
was warmed by checksum verification. Imports, downloads and output
validation were outside the recipe clock. All 183 timed workers ran
serially on the same CPU. No observations were trimmed or retried.

## Evidence and limits

* All 24 admission workers and 183 timing workers met their respective
  checks. Every timed candidate matched the captured stock values,
  selected rows, array descriptors and metadata. Checks include every
  output element via a digest and require restored bindings and no
  warnings. Only the admission runs traced dispatch.
* The installed wheel suite passed **21,077 tests and 389 subtests**.
  It reported 11 warnings and skipped two CCDProc modules. The dedicated
  consumer environment ran those files among 772 passing tests. The
  focused suite passed 2,640 tests including 561 for this change. Other
  checks include 227 Rust tests and 73 verifier tests. Suites overlap.
* Both stock and scoped runs passed all 44 upstream Astropy biweight
  tests and 419 Photutils tests, with two common skips in Photutils.
  The Astropy examples delegated. Photutils reached both Rust estimators
  153 times. A source-distribution rebuild reproduced all 78 installed
  package payloads byte for byte.
* The [finite enumeration](raw/finite.json) compared 686,280 estimates
  exactly against Astropy and checked an independent rational formula.
  The [larger stress grid](raw/stress.json) matched all recorded numerical
  bits. Conditional reasoning, environmental assumptions and outstanding
  equivalence obligations are in [PROOF.md](PROOF.md).
* In the [ten-library survey](../development229/SURVEY.md), 128 selected
  names accounted for 2,659 of 2,848 recognized direct call sites (93.4%).
  The mean share on a project omitted during selection was 61.7%.
  [Rechecks](raw/transfer.json) cover selected behaviors through both
  backends. Many names delegate. These figures cannot establish the
  frequency of those calls, native implementation coverage or the share of
  astronomers' workflows that run faster.

The current [103-entry API inventory](../../api-inventory.md) has 42
guarded, 29 partial and 32 reference entries. This study expands the
domain of three guarded entries. The implementation and measurements
remain experimental.
