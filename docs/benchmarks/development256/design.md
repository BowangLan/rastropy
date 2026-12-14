# Biweight benchmark protocol

## Why these tasks

The [Astropy table guide](https://docs.astropy.org/en/stable/table/operations.html)
describes aggregating by keys. The [biweight source](https://docs.astropy.org/en/stable/_modules/astropy/stats/biweight.html)
defines robust location and scale. We use the installed 7.2.4 source as the
executable reference. [IRSA's DR24 example](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
explains the per-object survey lists and quality flags. Our test combines
those building blocks into a variability screen. The choice of estimator,
20-visit minimum and 0.10 mag threshold belong to this study. Neither the
threshold nor the resulting sample establishes a scientific classification.

[Photutils' guide](https://docs.astropy.org/projects/photutils/en/stable/user_guide/background.html)
recommends robust estimators for contaminated backgrounds. Its [implementation](https://docs.astropy.org/projects/photutils/en/stable/_modules/photutils/background/core.html)
calls both Astropy functions. We exercise the estimators directly and also
request a complete interpolated background and noise map. In this version
`Background2D` has its own fused implementation. That is an important
control on any speed claim about downstream users.

The [public-code survey](../development229/SURVEY.md) supplies a ten-project
engineering sample. Static call sites, these recipes, their sizes and the
three estimator names carry no independent votes toward the nine-project
threshold. A package import resolving to Astropy earns no native coverage
credit. We have no frequency sample of individual astronomers.

## Fixed comparisons

A and B use unmodified Astropy. Each runs in a fresh process which checks
that Rastropy was never imported. C keeps the original classes and opts in
through a context. E changes the catalog's Table import to the local
subclass. D uses a different API that operates on the survey's lists
without expanding them into a table. C against A is the primary comparison.
Every measure uses the same packaged native code for C, D and E.

* **Catalog.** The real DR24 file in sky pixel 558 contains 899,259 rows.
  Read the first 22,781, 128,610 or 899,259 objects, by original file order.
  Keep visits with finite time, magnitude and uncertainty, positive error
  and zero `catflags`. Reject objects with fewer than 20 good visits. The
  three tiers contain 286,093, 1,633,407 and 13,950,584 retained visits.
  A, B, C and E use the same PyArrow row-group reads and NumPy filtering.
  Build an annotated table with one row per visit. Group by object ID and
  aggregate the default `biweight_location` and `biweight_scale`. Retain
  rows whose scale is at least 0.10 mag. D uses `read_lightcurves` and two
  packed reductions with the same annotations, cut and output requirements.
  Its callback stage includes key sorting. The public callback stage starts
  with an existing grouped table. D has no separately timed grouping step.
* **CCD tiles.** Read `ccd.037.0.fits` from the [Palomar LFC data](https://doi.org/10.5281/zenodo.3254683).
  Use unsigned pixel values returned by FITS. Subtract the float32 mean
  of columns 2056 through 2071 on each row. Use the upper left 512 × 512,
  2048 × 1024 or 4096 × 2048 available science pixels. Partition into
  nonoverlapping 32 × 32 boxes. Evaluate the two Photutils estimators,
  including each estimator's default clipping. Results have 256, 2,048 or
  8,192 entries. C activates `accelerate_biweight` after importing Photutils.
* **CCD maps.** Same detector, crops, estimators and scope. Use
  `Background2D` with 32-pixel boxes and default clipping, filtering and
  interpolation. Materialize both maps and both meshes. Verify the fused
  path is used, including in C. Never substitute a slower callable to
  manufacture a benefit.

Tiers overlap. Neither the sky sample nor the detector is replicated to
inflate size. All timings cover local reads through selection or output
materialization, including context entry and exit. The catalog context
manager object is created before the clock. The tile callback segment
includes scope exit. Excluded work includes startup, explicit imports,
pre-read file digest, input download and validation after computation.
Input hashing warms the file cache. First-use lazy initialization during
the recipe remains charged. There is no in-process warmup or result cache.

## Admission and measurement

A separate process per role and size (A, C and applicable D and E) checks
the full recipe. A represents both identical stock roles for admission.
These 24 runs can overlap test activity. Discard their timing for inference.
C and E must hit both Rust reductions on tables, D both on packed curves,
tile C both on arrays, map C neither. Each catalog gate also checks 257
evenly spaced output IDs by independently slicing the unsorted input and
calling stock scalar estimators. All engines must reproduce the complete
stock hashes, storage descriptors and metadata captured by [catalog.py](catalog.py)
or [ccd.py](ccd.py). The subclass is explicitly allowed only in E and
the packed case omits intermediate table state. Check scope restoration,
warnings and output ownership. Preserve any failure.

Pin the release, original evidence, [source](source.json), [test tree](tests.json),
inputs by digest, protocol, launcher and analysis before starting a timed job.
Run workers sequentially, CPU 1, thread limits one, hash seed zero. Use
fresh interpreters and disable tracing of dispatch for **all** timed calls.
Journal complete worker results with wall nanoseconds for each stage.
Outer CPU/wall and process peak RSS include verification. Reject missing,
duplicate, reordered or extra workers, inconsistent times, altered headers
and any captured output difference. No dropped outliers or automatic retries.
A stopped run is incomplete. [Environment](raw/environment.log) includes
the VM and versions. Background load, scheduling and cache variation persist.

Use five position-balanced catalog rounds per tier in order ABECD, BCADE,
CDBEA, DECAB, EADBC. Use all six permutations of ABC for each CCD recipe
as listed in [verify.py](verify.py), reversing the order for the maps.
There are 75 catalog and 108 CCD workers. This balances position, with
possible carryover for the catalog. No inference across machines.

## Analysis fixed before timing

Report the ratio of A's median to each candidate median. For every case,
draw 20,000 bootstrap samples of whole rounds with replacement using NumPy
seed 256 and take the 2.5 and 97.5 percentiles of the recomputed ratios.
A/B is a noise check. Label a direction only when its **control median**
is inside [0.95, 1.05], the candidate interval excludes one and its median
deviation exceeds both 5% and twice the control deviation. The stricter
100× screen requires the entire A/B interval inside [0.95, 1.05] and the
candidate lower endpoint at least 100. Apply separately to the total and
diagnostic segments. The small number of rounds gives coarse intervals.
They describe variability of this experiment, with no multiple-comparison
adjustment. A stage crossing the threshold gives no whole-recipe credit.
A changed API and a synthetic mix of stages give no drop-in credit.
