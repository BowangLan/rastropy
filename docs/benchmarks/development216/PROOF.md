# Radius search correctness and its limits

The specification is the installed [Astropy 7.2.4 matching code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/matching.py),
including index order, distance units, cache effects and exceptions.
The [public contract](../../sky-search.md) lists the domain.
The code under review is [the Python adapter](../../../src/rastropy/coordinates/matching.py)
and [the Rust implementation](../../../rust/src/sky_search.rs).

## Conditional proof for the discrete algorithm

Let P and Q be the already converted, ordered Cartesian query and catalog
arrays. Use the same arrays for the reference and candidate. Let s be one
for angular input and the largest absolute component for physical input.
For row i let r be its radius in radians or in the catalog distance unit.
The grid uses

```text
g = 10^-11 s + a r       a = 10^-5 for angles, 10^-12 for distances
L = max(0, r − g)        H = r + g
w = max(5 max(r), s max(0.65 / sqrt(m), 1 / 16384))
```

1. **Angular conversion.** In real arithmetic the Euclidean chord of
   angular radius r is 2 sin(r/2). Integrating 0 ≤ 1 − cos(x) ≤ x²/2
   gives 0 ≤ r − 2 sin(r/2) ≤ r³/24. On [0, 0.01] this is at most
   r/240000, strictly smaller than the angular part of the slack for
   positive r. No such correction is needed for a distance.
2. **Grid coverage.** Every point within distance H lies in the closed
   cube [P−H, P+H] coordinate by coordinate. For the same positive
   reciprocal applied to both inputs the cell function
   floor(x/w + 32768) is monotone. Enumerating both endpoints and all
   intervening cells on each axis visits every point of the cube. The
   bound w ≥ s/16384 and H/s ≤ 0.01000010001 keep even the query
   endpoints strictly between cell 16000 and 50000. Each key therefore
   fits in three disjoint 16-bit fields. Equal hashes can increase work
   only. Every catalog index is inserted once with its full key, and
   every link points to a strictly earlier index or the sentinel.
   The u32 sentinel is greater than every admitted row number.
3. **Classification.** A candidate with d² < L² is strictly inside the
   true ball in real arithmetic. One with d² > H² is outside. Contact
   with either threshold, including zero at L = 0, invalidates the whole
   row. Partial hits are truncated before left indices are appended.
   For a vector radius the adapter recomputes that entire row by the
   original scalar conversion and SciPy point search. A scalar boundary
   or an exhausted work or pair budget returns to the full reference.
   The grid cannot publish a prefix as a complete result.
4. **Order and multiplicity.** Each catalog index belongs to exactly one
   visited cell at most once. Coincident but separately labeled entries
   remain distinct. Rows are emitted in increasing query index.
   SciPy's [tree-to-tree source](https://github.com/scipy/scipy/blob/v1.18.1/scipy/spatial/ckdtree/src/query_ball_tree.cxx)
   sorts lists by catalog index. For a single
   [point query](https://github.com/scipy/scipy/blob/v1.18.1/scipy/spatial/ckdtree/src/query_ball_point.cxx)
   with default order and ordinary nonperiodic tree, the unchecked path
   scans the node interval and the checked path visits the less child
   before the greater child. Induction on those intervals gives the
   restriction of the tree permutation to hits. Sorting by inverse rank
   reproduces that sequence. The repair merge sorts stably on query
   index so it cannot reorder entries from a repaired row.

[Exact rational checks](bounds.py) verify the inequalities on chord slack,
cell span, integer ranges and the independent radial window. The grid
argument applies under the stated preconditions.
In floating point the additional obligations are that the rounded cube
encloses every possible reference hit, and no distance judged strictly
inside or outside by the rounded guard disagrees with SciPy. Monotone
rounding alone does not establish the latter. The margin allows for
conversion, multiplication, squared-distance and tree-bound errors. There
is **no uniform error proof** for the installed libm, unit conversion,
KDTree pruning and all exceptional floating-point states.

## Differential and finite checks

[Public tests](../../../tests/test_sky_search.py) compare both frames,
scalar and per-source limits, unit conversion, readonly strided input,
poles, longitude wrap, duplicate positions and empty answers. Exact
comparison includes concrete result and array classes, dtype, shape,
strides, flags, base type, units and bytes. Two calls exercise cold and
warm caches. Tree data, permutation, dimensions, extrema, key order,
retention and the special boolean replacement behavior are checked.
The checks also cover disable controls, pickling the exported functions,
wrong units, NaNs, invalid dimensions, bad cache keys, malformed caches,
message text, exception arguments and warning categories.

One exhaustive check fixes 32 equatorial queries at four longitudes
spaced by 90 degrees. Each of the four labeled catalog rows independently
takes any of those positions. The 256 assignments are run with 1 arcsec
and with apertures from 1 to 32 arcsec, giving 512 comparisons.
Only equal direction labels can match. Every catalog row therefore has
exactly eight matching queries, all separations vanish and each search
returns 32 ordered pairs. Exhaustion applies only to that finite family.

A public radius can be backed by a contiguous but unaligned buffer.
The [initial reproducer](raw/offset.py.txt) returned 32 pairs in Astropy and
raised ValueError at the native alignment check in the first wheel.
The [correction](align.patch) aligns only that converted radius buffer.
The 28 regression cases cover offsets 1 through 7, scalar and vector
radii, both metrics and immutable inputs. Direct calls to the internal
native function still reject every misaligned buffer before borrowing
a Rust slice. The separate [buffer inventory](../../../tests/test_native_buffers.py)
requires a case for every exported binding.

## Independent check on the measured data

[numerical.py](numerical.py) reads fixed-width coordinates and redshifts
from the original compressed file and computes angular apertures as
1 Mpc divided by angular diameter distance. This shares the Planck18
cosmology. The generated checks replay the specified PCG64 draws without
constructing SkyCoord objects.

For angular searches, sort by declination. Great-circle distance is at
least absolute declination difference, so each padded strip includes every
possible hit. For the physical fixtures, the triangle inequality implies
|d₁−d₂| ≤ 0.001 kpc. Only the same or adjacent 0.002 kpc radial strips
can contribute. Both distances exceed 0.49 kpc. Since squared physical
separation is (d₁−d₂)² + 4d₁d₂ sin²(θ/2), θ cannot exceed 0.003 radians.
The checks enforce those input bounds. Separate radial strips use disjoint
declination ranges. Each surviving pair is tested using the haversine
formula on the input angles. Sorted integer pair identifiers are compared
exactly, with uniqueness required. The check compares every returned
angle to within 10⁻¹⁰ degree and every physical length or dimensionless
chord to within 2 × 10⁻¹² in its output unit. These tolerances apply to
the independent formula only. The two library outputs must match byte
for byte, including order, at each benchmark gate.

## Remaining obligations

* The temporary query tree omitted by the native route must have no
  externally visible effects beyond its converted positions. Cache
  comparisons and reference tests supply evidence on ordinary inputs.
* Tests assume genuine unmodified frames, registries, equivalencies,
  transforms and nonperiodic SciPy trees with consistent permutations.
  Concurrent writes, arbitrary user hooks, observable allocation failures
  and transient state while a call is executing are outside this claim.
* A file hash binds the observed bytes. Reloading an NPY file cannot
  reconstruct alias graphs or prove ownership. The producer records
  layout, and live tests exercise mutability separately.
* The measured catalogs are sparse. Large or crowded apertures can spend
  time building a grid and then run Astropy. There is no lower bound on
  speedup, and no guarantee that all callers of the public API use Rust.
