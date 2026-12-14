# Solar differential rotation with spherical coordinates

**Both SunPy maps and both rendered figures matched Astropy.** The
[full example](https://docs.sunpy.org/en/stable/generated/gallery/differential_rotation/reprojected_map.html)
took 16.03 s with the scoped wheel and 19.49 s with the reference at
the median. The exploratory speed ratio was **1.216×** with a paired
95% interval of 1.086–1.327×. The ratio of two identical Astropy runs
was 0.967× with interval 0.879–1.059×, outside the stricter stability
window. Host variability limits the estimate.

**Zero of ten projects qualify for 100×.** The [preselected engineering
profile](../../workflow-mix.md) requires nine independent successes.
This solar observation measures one public recipe. A
[study of all ten packages](SURVEY.md) found 85 names called in multiple
projects. Source incidence and import compatibility cannot establish
80–90% native coverage. The [separate inventory](../../api-inventory.md)
still lists 33 guarded, 18 partial and 52 forwarded entries. It excludes
these scoped representation methods.

[Usage](../../solar-geometry.md) · [Table](METRICS.md) ·
[Interactive comparison](timings.html) · [Audit](AUDIT.json) ·
[Parity and gaps](PROOF.md) · [Reproduce](REPRODUCE.md)

## Changes in this build

The [initial geometry work](../development228/REPORT.md) accelerated
55 large rotations and 160 wraps. One diagnostic [profile](raw/ops.log)
of the reference measured 4.68 s in 88 large transforms, 1.89 s in
22 ERFA p2s calls and 1.49 s in 22 s2p calls. Profiling changes execution
time and nested measurements overlap. We used this information to choose
operations, following the profiling approach in
[fast-anything](https://github.com/EL4CTEO/fast-anything).

The [Rust kernels](../../../rust/src/geometry.rs) now convert between
Cartesian and spherical data, including unit-sphere directions. The
[Python adapter](../../../src/rastropy/_geometry.py) also accepts
exactly representable integer rotation matrices and selected mixtures
of Distance and Quantity. It preserves the original Astropy constructors
and performs no global installation on import. These paths are opt-in.

During the full replay the wheel handled **86 of 88 large rotations,
51 of 53 large conversions and 160 wraps**. The four large declines
contained NaNs with different signs. Smaller and unsupported calls went
to Astropy. Each number describes the same one observation. The
old and new wheels were measured in separate sessions, so comparing
their ratios cannot isolate a causal improvement.

## What was checked

The [pinned SunPy source](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py)
retains all 28 statements with one extra terminal newline. The
[real sample](../../data-discovery/sunpy-aia155/README.md) is a 1024²
SDO/AIA 171 Å image observed on 7 June 2011. Credit goes to SDO/AIA and
the AIA science team. The example advances the observer date by five
days. With the spherical screen, 542,925 pixels had finite values,
compared with 352,289 without it. All 190,636 additional finite pixels
and all previously finite positions matched in both implementations.

Checks include raw image bytes, NaN payloads, recorded WCS and metadata,
units, selected class bindings, warning sequence and both Agg draws.
The preflight compared statement checkpoints across all three roles.
All 39 warmup and timed outputs matched the same fingerprint. We also
ran all three preflight roles in a separate uv environment. The
[proof record](PROOF.md) identifies unobserved state and two failures
in the wider test suite.

## Measurement design

A1 and A2 run the same original Astropy implementation. R enters
`rastropy.accelerate_geometry()` for each timed task. No tracing or
reference result caching in the timed region. Use a single process per
study, one CPU affinity per process and one numerical thread. The host
was shared. Suite execution, compilation and other studies sometimes ran
on other cores, sharing memory bandwidth. Process high-water marks were
679.8 MiB for the example and 361.2 MiB for the component matrix, shared
across roles. They cannot measure the memory cost of one role alone.

* **Workflow.** Local FITS read, both contexts and reprojections, plots,
  explicit draws and scope entry and exit are timed. Exclude interpreter
  startup, preloaded dependencies, network, compilation, forced collection
  before the timer, snapshot comparison and figure closure. After a warmup
  per role, each of the six permutations runs twice in seeded shuffled
  order on CPU 2. These are warm local-file measurements.
* **Components.** Use the first admitted million-row input for each of
  five observed call patterns. The sixth, XYZ to direction, applies a
  unit-spherical inverse to the same observed Cartesian input. It is
  derived. The medium tier takes a 131,072-row prefix. Large uses all
  1,048,576 rows. Super repeats the data four times to exercise storage
  at 4,194,304 rows. These are correlated data, with no additional
  independent observations. The clock covers the public call and
  per-call scope, excluding setup and validation. The ERFA control
  works on bare arrays with scaling, stacking or longitude normalization
  where needed. It omits class and unit construction. After warmups,
  each four-round block rotates a seeded permutation so each role
  occupies each position. There are 16, 12 and 8 rounds on CPU 1.
* **Statistics.** Use the ratio of wall-clock medians and 2,000 paired
  bootstrap draws over rounds, retaining all completed samples. Intervals
  are percentile estimates conditional on the measured runs. No correction
  for multiple comparisons or serial dependence. The exploratory rule
  requires at least five rounds, A1/A2 within 5% of one, departure from
  parity greater than both 5% and twice observed A/A drift, and an interval
  excluding one on the corresponding side. The strict stability rule also
  requires the whole A/A interval inside [0.95, 1.05]. Project qualification
  requires verified full-state parity and a speed lower bound of 100×.

## Where the numbers help

Five component cases favored Rastropy, twelve were inconclusive and
one favored Astropy. At 131,072 rows, XYZ to spherical improved from
9.14 to 6.41 ms. The forward unit-sphere call **regressed from 6.31 to
7.66 ms**. Leave the scope off for that isolated workload. The 2.15×
large rotation point estimate failed the A/A screen. All rows and
controls appear in the [tables](METRICS.md).

The next performance question is how much work the forward and reverse
coordinate mappings can safely share. Even eliminating several seconds
of conversion cannot bring this example down to the roughly 195 ms
needed for 100×. The remaining transformations, interpolation, I/O and
figure rendering must be measured as part of the same recipe.
