# SDSS photometry by quasar name

Repeat the [indexed selection study](../development336/METHOD.md) on
[SDSS DR7 quasars](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
with a fresh index per visit. Use the [same archive and target order](../development335/measure.py).
The target list orders objects by measured redshift. Each name is exactly
19 ASCII characters. FITS stores the name as bytes. The request array
contains Unicode strings.

| Input | Requested names | Returned rows | Bands |
| --- | ---: | ---: | --- |
| Medium | 10,000 | 10,000 | g |
| Large | 105,783 | 105,783 | g |
| Full | 105,783 | 528,915 | u, g, r, i, z |

The data sets overlap. They test dense, successful retrieval in a fixed
survey. They do not measure sparse queries or failed searches. This is
a separate catalog workload with no votes in the ten-project score.

## Comparisons

Use one release build. Each visit calls Table.read, adds the index,
looks up all names with `table.loc_indices[names]`, gathers the original
list with `table[positions]` and writes a new FITS file.

* Stock and Repeat use Astropy with no active scopes.
* Ordered enables `accelerate_index_lookup(dense_names=False)` and
  `accelerate_indexed_slicing()`. This is the previous search algorithm.
* Rastropy uses the same scopes with the new default, `dense_names=True`.
  This is the only switch between the two accelerated visits.

Measure wall and process CPU time in nanoseconds including scope entry
and exit. The primary clock covers FITS input through output, without an
fsync. The other clocks measure lookup and total selection. Gather is
the within-visit difference. Times overlap. Interpreter startup, archive
retrieval, test preparation, explicit GC before each visit, dispatch audit
and checking the output are outside the scored clocks. File caches may
be warm. Report the process RSS high-water mark, shared by all arms and
including validation.

## Schedule and validation

Use four x86-64 Linux jobs, pin each to one logical CPU and limit numerical
libraries to one thread. Rotate size order by slot. Start a new interpreter
for each size. The [driver](measure.py) first runs each arm once to check
dispatch. Keep all eight subsequent rounds. Each block of four uses a
Williams design. Each treatment occupies every position once and precedes
each other treatment once. Shuffle labels and order within each block
with random.Random, seeded with 345202612 plus ten times the job slot
plus the zero-based size number. Use no timing exclusions or retries.

Require each position to match the independent source-row oracle as a
NumPy int64 scalar in an ordinary list, private output columns, matching
input and output index state and identical FITS hashes. Check for
warnings, binding restoration, list conversion and dense row relabeling.
Require a successful Rust name-run lookup in the new arm and ordered
search in the previous arm in the unscored audit. Cross-check every
observation against the [original study](../development335/REPORT.md).

Report median time across the 32 scored visits for each arm and tier.
Compute the median of within-round ratios, resampling whole rounds with
replacement inside each fixed host. Use default_rng(345202612), shape
(10000, 4, 8), with central 95% percentile intervals. If the Stock / Repeat
interval extends outside 0.95–1.05, withhold claims for that comparison.
Otherwise require a median above 1.05 with a lower bound above 1 to
declare a gain, or below 0.95 with an upper bound below 1 for a regression.
A 100× result requires the lower bound to exceed 100. Separate the full
FITS operation from the prepared name search.

Follow the [workflow](../../../.github/workflows/sdss-name-runs.yml)
to replay with uv, the locked packages, Rust and the verified catalog.
