# Scalar FK5 epochs and pixel batches

The first [tutorial comparison](METHOD.md) accepts FK5 only when
its epoch is Astropy's shared J2000 object. A local observation
found separate but equivalent TT epochs in the Herschel WCS. The
next run tests the revised code at a separate commit. It repeats the
Herschel variant with the same four arms and eight rounds regardless
of the outcome of the earlier job. Report the two runs separately.
No between-host ratio or comparison of medians across commits estimates
the incremental effect of changing the epoch key.

## Sky coordinates from measured images

Use the [IRSA 350 µm image](https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits)
whose digest is pinned in [replay.py](../development264/radio/replay.py).
Use Astropy WCS to project the centers of all 2,141 × 2,407 pixels into
FK5 longitude and latitude. Select prefixes of that row-major grid,
including sky positions in masked parts of the footprint. The batches
simulate rendering or streaming patterns. They are not actual catalog
sources or five independent observations.

| Case | Positions | Positions per call | Reason |
|---|---:|---:|---|
| Markers | 512 | 2 | Short segments like pairs of tick positions |
| Spines | 48,000 | 1,000 | Boundary sampling as in the WCSAxes tutorial |
| Medium | 65,536 | 4,096 | A portion of the field |
| Large | 1,048,576 | 4,096 | About one million coordinates |
| Entire field | 5,153,387 | 4,096 | Every pixel, with a shorter last batch |

Measure FK5 to Galactic conversion with the original WCSAxes
`CoordinateTransform.transform`. Use four separate persistent
interpreters on a single logical CPU with numerical thread limits of
one. Prepare the source frame and read-only input views before timing.
Time each full group of calls and concatenate all output pairs.
Compare original Astropy, independent original repeat, and the original
call with the overlay scope. Include scope entry, first-call validation
and exit in every scoped visit. A fourth process calls stock Astropy
**once** on the entire prefix and skips concatenation. This tests
whether using a larger batch is a better choice when memory permits.

Use one unscored traced round and twelve balanced timed rounds at each
size. Check identical inputs, output bytes, dtype, shape, layout, writable
ownership, warnings, original bindings and routes. Record wall time,
process CPU time and peak RSS. Earlier cases count toward process peak
memory. Compare stock / scoped and bulk / scoped using the [tutorial
decision rules and bootstrap seed](METHOD.md). The bulk comparison
favors one stock call when its ratio is below one. These tests add no
project votes.

Run `bash docs/benchmarks/development318/grid.sh "$(mktemp -d)"` at
the measured revision. For the separate six-figure replay use
`bash docs/benchmarks/development318/measure.sh hhli "$(mktemp -d)"`.
