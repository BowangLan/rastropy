# Matching ZTF sources and measuring angular offsets

Follow [Astropy's matching and offsets example](https://docs.astropy.org/en/stable/coordinates/matchsep.html).
Use real [Zwicky Transient Facility](https://irsa.ipac.caltech.edu/Missions/ztf.html)
DR24 light-curve object positions from five HATS Parquet files in
[IRSA's public cloud archive](https://irsa.ipac.caltech.edu/cloud_access/index.html).
The exact parts, lengths and SHA-256 values are in
[index_lookup.py](../../../benchmarks/index_lookup.py). We use their
stored sky positions and identifiers, without synthesizing, repeating
or perturbing any row. These are object records. Distinct records can
represent the same astrophysical source.

| Size | Input rows | g-band queries | r-band reference rows | Pairs under 1″ | Rounds | Calls per visit for each component |
|---|---:|---:|---:|---:|---:|---:|
| Medium | 65,536 | 39,585 | 25,951 | 11,932 | 16 | 5 |
| Large | 899,259 | 405,661 | 493,598 | 215,920 | 12 | 2 |
| Super | 4,339,839 | 1,755,069 | 2,584,770 | 1,129,360 | 8 | 1 |

Medium is a prefix of part 558. Large uses that part in full. Super
combines it with parts 385, 386, 557 and 605, in this order. These
overlapping cuts do not increase the ten-project denominator. The
selection and timing rules are fixed before publication runs.

## Calls in each visit

1. **Match and measure** runs once. Start from the read-only in-memory
   columns and precomputed band flags. Select each band, promote its
   float32 degrees to float64, construct both ICRS SkyCoords, call
   `match_to_catalog_sky` and retain the nearest red counterpart for
   each green object strictly within one arcsecond. Build a fresh tree
   each call. Retain the two identifier lists. Compute paired offsets
   with `spherical_offsets_to`, convert to milliarcseconds and take
   each component's median. This one-way association permits repeated
   matches. The threshold is a study choice without an inferred
   probability of physical association.
2. **Matched offsets** calls `spherical_offsets_to` on the two prepared
   float64 catalogues containing the same pairs.
3. **Field offsets** measures the position of every object relative
   to the first stored position, using a scalar float64 origin and
   the original float32 target coordinates. No tangent-plane
   approximation is applied.

## Controls and checks

Run four isolated processes in [balanced order](../development275/schedule.py)
on one logical CPU per size. Two stock workers never import Rastropy.
The previous build is `5a9c1a762f40177a11afa7b2b236da4d72b1f1d8`.
Compile both release wheels with the same compiler and lockfiles.
Both builds use `accelerate_geometry(workers=1)` with stock Astropy
classes and methods. Include scope entry and restoration in each call.

Prime the offset frame and ERFA registry in all workers. Run one
additional traced warmup visit per worker, requiring a native offset
on the current build for each call. Exclude downloads, file parsing,
input setup, imports, collection, heap trimming and result checking.
Record wall and process CPU time for each call. RSS includes worker
setup, warmup and checks, and is cumulative within a worker. Compare
outputs on every invocation including warmup against the first stock
observations. Check value bytes, types, shapes, strides, units, empty
warning lists, storage, original bindings and input fingerprints.
The two methods of obtaining matched offsets must agree exactly.

Report the median of within-round wall-time ratios after averaging
calls within a visit. Retain every round. Use the existing
[paired bootstrap](../development284/analysis.py) with 10,000 whole-round
resamples, default_rng seed 2842026, percentile limits 2.5 and 97.5.
Require the entire stock/control interval within [0.95, 1.05].
Under a stable control a gain requires median above 1.05 and lower
limit above 1. A regression requires median below 0.95 and upper
limit below 1. All other comparisons are inconclusive. Intervals
assume exchangeable paired rounds on a single host. They omit
cross-host variation and multiple testing. No result here adds a
qualification to the original project mix.

## Reproduce

Use a full Git clone at the measured revision with Linux x86-64, uv,
Rust, unzip and a C compiler. Run each tier in a new directory. Set
`ZTF_DIR` to reuse verified files. The largest tier downloads about
1.6 GiB and needs memory for four resident Python processes.

```sh
for tier in medium large super
do
    out=$(mktemp -d)
    bash docs/benchmarks/development307/measure.sh "$out" "$tier"
done
```
