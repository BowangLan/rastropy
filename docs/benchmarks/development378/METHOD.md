# How the common-call comparison works

What does one Astropy call look like before and after enabling its
Rastropy scope? We use the same [short functions](../../../examples/common_calls.py),
the same data and one CPU. The selection rule, inputs, behavior
checks, scheduling and interpretation below are fixed before the
hosted run. No minimum speedup is required for inclusion.

## Choose names and call forms before looking at the timings

1. Start with the [notebook survey](../development368/README.md)
   and [ten package survey](../development229/SURVEY.md). Include
   names seen in at least **25 notebooks or seven packages**. Count
   each notebook only once per name. These thresholds are an
   editorial choice to include widely seen imports from either
   sample. The package threshold admits `Quantity` and `Unit` even
   though they have relatively few direct notebook calls.
2. Rank the resulting 11 names by notebook count. For each use the
   **most common combination** of positional count and keyword names
   in the notebooks, even for the two package selections. Each winner
   is unique. The [scanner](forms.py) records an [example](forms.json)
   for every combination. The [signature check](selection.py) parses
   the code used in the benchmark and compares each call against
   these counts.
3. Pick concrete inputs separately. A call with one argument can
   take very different types. We know the syntax of the notebooks,
   not the values, file formats or sizes encountered at runtime.
   These are examples of using those APIs. A reference to `Table.read`
   in a notebook does not imply its table is FITS or that a Rust path
   would be selected.
4. Keep a scalar `Quantity` loop in the 11 primary cases. Include one
   **additional** case collecting a list of measurements in a single
   call. Both take two arguments, both are supported by
   [Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L228-L259),
   and only the list case selects the collection kernel. Their
   results differ in type. Never compare the two times as alternatives
   returning the same object. The extra case earns no additional vote.

| Survey count | One or more calls match | Every direct call matches | Matching sites |
|---|---:|---:|---:|
| Name in the 11 | 184 / 214 notebooks | 88 / 214 | 1,421 / 2,031 |
| Name and selected argument form | 147 / 214 notebooks | 29 / 214 | 890 / 2,031 |

Among the 10 packages, 1,140 of 2,848 direct sites use these names.
The argument-form counts above use notebooks only. The denominator of
214 excludes 99 notebooks with no recognized direct site. Attribute
calls on instances, dynamic imports, runtime loops and code outside
this sample can have very different distributions. Weights derived
from counts of source lines would miss much of this. Keep the
[ten project measurements](../../workflow-timings.md) separate.
See [the aggregation](usage.py) for the exact calculations.

## Inputs and measured calls

| Astropy call | One timed invocation | Rastropy context after `rt.` |
|---|---|---|
| `fits.open(path)` | Keep the science and error planes after closing 15 JWST files | `accelerate_fits_open()` |
| `Table.read(path)` | Read the SDSS DR12Q superset by extension inference | `accelerate_fits_tables()` |
| `fits.getdata(path)` | Read five unsigned M13 CCD frames | `accelerate_fits_getdata(unsigned=True)` |
| `Table(records)` | Copy a fresh FITS record array and decode names from DR12Q | `accelerate_table_records()` and `accelerate_fits_text()` |
| `fits.getheader(path, 1)` | Return 15 editable science headers | `accelerate_fits_getheader()` |
| `SkyCoord(ra=ra, dec=dec)` | Construct coordinates from the DR12Q degree arrays | `accelerate_coordinates()` |
| `fits.getval(path, "DETECTOR")` | Read one primary keyword in each of 15 JWST files | `accelerate_fits_getval()` |
| `WCS(header)` | Build 20 projections from extensions 1 and 2 of ten TESS exposures | `accelerate_wcs_headers()` |
| `fits.info(path)` | Print 15 JWST extension summaries to a fresh `StringIO` | `accelerate_fits_info()` |
| `u.Quantity(value, u.deg)` | Attach units to 4,096 separate right ascensions | `accelerate_quantities()` |
| `u.Unit(word)` | Parse 102 public literals including failures | `accelerate_unit_parsing()` |
| `u.Quantity(points, u.deg)` | Combine 4,096 already prepared scalar quantities | `accelerate_quantities()` |

The [image manifest](../development373/files.json) and
[download code](../development373/inputs.py) identify five M13 frames
from the Astropy tutorials, 15 JWST NIRSpec exposures from MAST and
ten TESS full frame images. The
[SDSS catalog](https://www.sdss4.org/dr12/algorithms/boss-dr12-quasar-catalog/)
has 546,856 rows and 23 fields. Across 31 unique FITS files the
script verifies 526,582,080 bytes. Several operations reuse files.
The [literal sample](../development299/literals.json) retains source
order and multiplicity, including strings that may need a project’s
custom registry. Our test uses Astropy’s default registry.

Prepare fresh [inputs](inputs.py) before each visit. This includes
initial record loading for `Table(records)`, reading the TESS headers
for `WCS`, constructing native float64 degree columns for `SkyCoord`
and gathering the first 4,096 right ascensions for both `Quantity`
tasks. Preparing the list of existing quantities is excluded from
the collection time. All other FITS cases include the file calls.
Mapping a plane leaves much of the pixel access until later. A
summary printed to memory excludes terminal rendering. None of the
operations measures internet or cold-storage latency.

## What must match?

* Use an isolated stock process with [Astropy 7.2.4](https://github.com/astropy/astropy/tree/v7.2.4),
  NumPy 2.5.5 and CPython 3.12.16 to regenerate the [recorded
  observations](observed.jsonl) before timing. Compare the regenerated
  records with the pinned ones. Allow one cross-machine difference,
  the digest of the WCS forward and inverse positions and footprint.
  These floating-point calculations use system libraries. Require
  finite coordinates and an inverse residual at most 0.001 pixel.
  On each machine require **exact equality** to the local stock
  result, including every transformed byte. Recheck after timing.
* Check [every timed result](outcome.py). For FITS images compare
  each array, layout, mapped offsets, sharing within and across
  exposures and ownership against the [mapped](../development374/PROOF.md)
  and [unsigned](../development376/PROOF.md) references. For DR12Q
  compare packed data, column metadata, masks and layout or the
  [copied column bytes](../development367/PROOF.md) and text cache.
  Perform local edit checks on copied columns and inspect the original
  record storage. Check exact detector names and printed output.
* Compare header card state, keyword indices, an edit sequence and
  a serialization round trip on the first returned science header.
  For TESS check input header state after construction, WCS
  serialization, SIP arrays, transforms at four points and corners.
  Verify ICRS class, frame, shape, angles, slices, storage, units
  and every input degree. For quantities inspect dtype, owners,
  values and an edit. Check parsed unit classes, bases, powers,
  scales, shared identities and all 14 `ValueError` positions and
  messages. Compare warning category, message, source basename and
  line including 21 DR12Q and 20 TESS warnings per invocation.
* Reject [14 deliberately changed outcomes](negative.py) including
  two dropped warnings. Check [scope activation and restoration](bindings.py),
  even for the scalar delegation. Check dispatch counts in warm-ups
  only. The 102 literals include 60 Rust parses and 14 fallback
  parses with Rust suggestions. The remaining calls do not enter
  these instrumented branches.
* These are differential checks on fixed inputs. They establish no
  universal equivalence, failure behavior on untested inputs or
  formal bound on execution time. Hardware, library versions,
  argument types, file layouts, masks and custom registries can
  change the result or which code runs.

## Timing and decisions

Use [one release wheel](measure.sh) with one logical CPU and one
thread per numeric library. Use the [same host and scheduler](study.py)
for all tasks. Start four fresh persistent workers per task. Two
execute the original code without importing Rastropy. Two use
the scope around the identical call sequence. Each worker warms
up once before 48 serialized rounds. In each of 12 blocks randomize
worker labels and row order for the four cyclic shifts of 0,1,3,2.
Every worker occupies each position once and precedes each other
worker once within rows per block. Seed 3,782,026 plus the zero-based
task position. Retain all 2,304 timed visits and 48 warm-ups. Stop
on a failed check and keep completed tasks.

The [timer](run.py) includes the Python loop, call, dispatch,
scope entry and exit, warning capture, exception handling and creation
of returned objects. Exclude imports, process launch, dispatch profiling,
input preparation, explicit garbage collection, verification, result
destruction and communication. Record process CPU time and peak RSS
including imports and checks separately from elapsed time.

Report the elapsed medians of the first stock and first scoped
worker. Compute speedup as the median of the 48 **paired** elapsed
ratios, each stock time divided by the scoped time from that round.
Use 10,000 whole-round bootstrap resamples per task with
`np.random.default_rng(3782026)` for the 2.5th and 97.5th percentiles.
Use the same resamples to compare each first worker to its repeat.
Withhold a speedup if either repeat interval extends outside
0.95–1.05. Call an eligible result faster if the median exceeds
1.05 and the lower endpoint exceeds one. Call it slower if the median
is below 0.95 and the upper endpoint is below one. The rest are
inconclusive. Require a lower endpoint at least 100 for 100×.
These are exploratory intervals for one run with warm files. No
correction for multiple comparisons. Count all 11 primary cases in
the denominator even when estimates are withheld.

## Reproduce with uv

From a clean checkout of the measured commit on Linux x86-64, with
Rust, uv, curl, taskset and unzip installed, run the following. Set
`COMMON_INPUTS` to a directory of the 31 original FITS files to
reuse an existing download.

```bash
out=$(mktemp -d)
bash docs/benchmarks/development378/measure.sh "$out/common"
```

To repeat the offline source selection use the [notebook cache
instructions](../development368/README.md) and pass the folder
containing the bare repositories as `cache`.

```bash
export PYTHONPATH="$PWD"
study=docs/benchmarks/development378
uv run --locked --no-sync python -B "$study/forms.py" "$cache" | cmp - "$study/forms.json"
uv run --locked --no-sync python -B "$study/selection.py"
```
