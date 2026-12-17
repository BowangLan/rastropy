# ZTF DR24 nearest-neighbor study design

Use the [Astropy catalogue matching workflow](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
and the same five real ZTF DR24 HATS partitions as the
[angular offset study](../development307/METHOD.md). The public
[IRSA cloud archive](https://irsa.ipac.caltech.edu/cloud_access/index.html)
provides the input rows. [index_lookup.py](../../../benchmarks/index_lookup.py)
pins their byte digests, lengths and column selection. No rows are
replicated, shuffled or synthesized.

## Sizes and execution

| Cut | Rows | g queries | r catalogue | Within 1″ | Paired rounds | Calls per visit, complete / fresh / cached |
|---|---:|---:|---:|---:|---:|---|
| Medium | 65,536 | 39,585 | 25,951 | 11,932 | 16 | 1 / 3 / 3 |
| Large | 899,259 | 405,661 | 493,598 | 215,920 | 12 | 1 / 1 / 1 |
| Super | 4,339,839 | 1,755,069 | 2,584,770 | 1,129,360 | 8 | 1 / 1 / 1 |

Medium takes the prefix of part 558. Large takes all of 558.
Super adds 385, 386, 557 and 605 in order. These overlapping data cuts
are supplemental to the ten-project selection. The one-arcsecond cut
is a choice for this analysis and allows many-to-one associations.

1. **Complete match and measure.** With read-only memory-mapped columns
   and band masks ready, select both bands, promote float32 positions to
   float64 degrees and construct both ICRS SkyCoords. Build a new SciPy
   tree, find the nearest r record for every g record, select separations
   strictly below one arcsecond and gather both identifier arrays.
   Measure paired spherical offsets, convert to milliarcseconds and take
   both medians. Retain the tree until the checks finish.
2. **Fresh tree.** One `green.match_to_catalog_sky(red)` with prepared
   coordinates. Remove the previous tree before starting the clock.
   Include the real tree construction, any private index, the query,
   angular separations, chord distances and cache installation.
3. **Cached tree.** Repeat that public call with the tree left by
   the final fresh-tree call. Require the identical tree object to
   survive. This is a control for existing cache behavior.

Downloads, column extraction, initial frame registration, imports,
collection, heap trimming and result checks are outside timing. The
scoped builds enter and exit `accelerate_geometry(workers=1)` on every
call. Two stock processes never import Rastropy. The previous build
is `a02e27e6142680567737458cd99fe0990d2f5ed1`. The new build differs
in the nearest-neighbor path. Both use release wheels and the same
compiler and locked libraries.

## Measurements and decisions

Use [the shared schedule](../development275/schedule.py) for balanced
four-process rounds on one logical CPU per runner. After setup, perform
one untimed-for-analysis visit including dispatch and Python call
profiling. Record SciPy query lengths in this visit only. The fresh Rust
path must return 1, 127 and 1,416 ambiguous rows respectively to SciPy,
as observed in local development. Other visits in that control use a
full SciPy query. Require every timed sample to be free of tracing.

Before accepting a measurement, compare every observed output with
the first stock observations on the same host. Check the three returned
arrays, identifiers, mask, offsets and medians where applicable. Inspect
the index ownership chain, angle types, writeability and tree identity.
Hash all four tree arrays and compare node counts. The extracted matches
must agree across the three cases. Check warnings, restored methods and
unchanged input bytes. An error stops the run.

Report the median of within-round wall-time ratios after averaging
each batch. Preserve all rounds. Use the same [paired bootstrap](../development284/analysis.py)
with 10,000 whole-round resamples, NumPy seed 2842026 and 2.5th and
97.5th percentiles. Require the stock/control interval within [0.95, 1.05].
Under a stable control report a gain only for a median above 1.05 and
lower limit above 1, or a regression for a median below 0.95 and upper
limit below 1. All other comparisons are inconclusive. Process CPU
time and cumulative worker peak RSS include separate fields. RSS includes
setup, earlier visits and checks. The intervals assume exchangeable
rounds and omit cross-host variation and multiple testing.

## Run

Use a full Linux x86-64 Git clone, uv, Python 3.12.16, Rust, unzip and
a C compiler. Each run needs room for four processes and up to about
1.6 GiB of input downloads. Set `ZTF_DIR` to reuse those files.

```sh
for tier in medium large super
do
    out=$(mktemp -d)
    bash docs/benchmarks/development308/measure.sh "$out" "$tier"
done
```
