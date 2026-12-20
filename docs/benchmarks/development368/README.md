# Which Astropy methods should we benchmark?

FITS and table reads stand out in [seven public tutorial collections](#source-selection).
Unit constructors and WCS appear across many of the [ten library releases](../development229/SURVEY.md).
Check both sources before deciding where to measure next.

<picture>
  <source media="(max-width: 600px)" srcset="sources-mobile.svg">
  <img src="sources.svg" alt="One count per source. fits.open appears in 106 of 313 notebooks and 7 of 10 libraries, Table.read in 62 and 4, WCS in 29 and 8, and Quantity in 6 and 8.">
</picture>

Each bar represents a fraction of its own sample. The figure includes every
spelling seen in at least 25 notebooks or seven libraries. A direct call to
`u.Quantity(...)` counts. Multiplying by `u.m` or calling `x.to(...)` on a
quantity is invisible here. In particular, low constructor counts can coexist
with extensive unit arithmetic.

[All 99 names with examples and per-collection counts](REPORT.md) ·
[Notebook records](notebooks.jsonl) · [Code for the charts](report.py)

## How fast are those operations?

The [11-call comparison](../development378/README.md) uses these names
in the same order on one CPU. The [argument counts](../development378/SOURCES.md)
show which combinations of positional and keyword arguments we tested.

The [timing explorer](../../compare.html) shows original Astropy and
Rastropy code for measured examples. Each comparison applies to a particular
input, scope and amount of work. Select the row closest to your script.

| When your notebook uses | Compare | What changes |
|---|---|---|
| `fits.open`, `fits.getdata` | [One open vs. separate calls](../development374/README.md) | Prepare Astropy image HDUs lazily or locate each image directly |
| `ZScaleInterval` | [Display ranges and previews](../development375/README.md) | Select the same valid sample in Rust, then let Astropy fit it |
| `fits.open`, `fits.getdata` | [Palomar frames](../development251/REPORT.md) | Convert private integer buffers while Astropy manages files |
| `fits.getdata` | [Maps, private arrays, cutouts and flags](../development373/README.md) | Locate unscaled images in Rust and let Astropy read the arrays |
| `fits.getdata` | [Unsigned CCD frames and quality planes](../development376/README.md) | Read physical pixel values, count flags and export a mean bias |
| `fits.info` | [Summaries of 56 files from six archives](../development372/README.md) | Extract the HDU fields in Rust before Astropy formats the output |
| `fits.getheader` | [Hubble exposure list and survey column names](../development370/README.md) | Read editable primary and first-extension headers from local files |
| `fits.getval` | [JWST exposure selection](../development369/README.md) | Read ordinary primary keywords, with optional reuse for fixed files |
| `Table.read` | [FITS table imports](../development349/README.md) | Check eligible fields for missing values |
| `Table(fits.getdata(...))` | [SDSS table imports](../development367/README.md) | Copy fields and optionally decode strings |
| `SkyCoord` | [Catalog coordinates](../../coordinates.md) | Parse or convert selected input forms |
| `WCS(header)` | [TESS image headers](../development304/README.md) | Prepare the header for WCSLIB |

The table links to separate experiments. A match in spelling cannot establish
that a notebook supplies eligible inputs or that its runtime is dominated by
the measured operation. The [project results](../../workflow-timings.md)
still give each selected project one vote. We have no measured distribution
of all astronomers' workflows.

## Source selection

We chose maintained public tutorial and example collections with
Python source covering optical imaging, spectroscopy, archive access,
infrared reduction, time series and radio astronomy. We inspected these
entry points and froze the source commits in [revisions.txt](revisions.txt).

* [Learn Astropy](https://github.com/astropy-learn/astropy-tutorials/blob/30bd5ef52e59221f5983493ad7139c4374b16e66/README.md) links to 22 tutorial repositories. Count them as one collection.
* The Space Telescope Science Institute publishes [HST notebooks](https://github.com/spacetelescope/hst_notebooks/blob/main/index.md), [JWST pipeline examples](https://github.com/spacetelescope/jwst-pipeline-notebooks) and [MAST archive tutorials](https://github.com/spacetelescope/mast_notebooks).
* [DESI tutorials](https://data.desi.lbl.gov/doc/tutorials/) cover its [spectroscopic survey code](https://github.com/desihub/tutorials).
* [Lightkurve tutorials](https://lightkurve.github.io/lightkurve/tutorials/index.html) live in the [Lightkurve source tree](https://github.com/lightkurve/lightkurve).
* [Radio Astro Tools](https://github.com/radio-astro-tools/tutorials) includes spectral cubes and interferometry.

This is a convenience sample. HST, JWST and MAST share an institution.
Some authors and exercises overlap. DESI meeting material and example
files in the project trees are included. Sample sizes vary. Repositories
written in other languages, private projects and unpublished scripts fall
outside this search. The [Astropy project paper](https://arxiv.org/abs/2206.14220)
provides context for the package ecosystem. The [user survey announcement](https://aas.org/posts/news/2025/03/first-astropy-user-survey-now-open)
does not provide workflow frequencies.

## Counting rules and checks

* Inspect every tracked regular `.ipynb` file at the 28 revisions. The
  [collector](collect.py) reads Git blobs without running notebook code.
  Check the object IDs and per-repository totals. From 323 files, remove
  six archived DESI notebooks, one MAST contributor template and three
  Astropy indexes with no nonempty code. All other notebooks declare Python.
* Deduplicate the ordered arrays of nonempty code cell sources. Normalize
  CRLF and outer newlines. Ignore outputs and prose. All 313 remaining
  notebooks have distinct code. Similar examples, renamed variables and
  differences in comments or formatting can still count twice.
* Parse cells in file order with CPython 3.12. [The scanner](scan.py)
  preserves boundaries. It retries syntax errors on standalone top-level
  `%` or `!` lines by blanking that line. It skips a whole cell for
  `%%` magics or remaining syntax errors. The source table records these
  decisions by one-based position among nonempty code cells.
* Apply the [same binding rules as the library study](../development218/direct_calls.py).
  Require a unique top-level import on an earlier line. Count only calls
  that trace back to it through dotted attributes. Drop any name assigned
  elsewhere, even in an inner scope. Star imports disqualify all bindings.
  Count each direct call site once and each spelling once per notebook for
  the main ranking. Different module paths to the same class count separately.
* Of 7,035 cells, 259 needed filtering, 86 used whole-cell magics and 20
  could not be parsed. Restricting the sample to the 110 plain notebooks
  still puts `fits.open` and `Table.read` first and second. That restriction
  excludes every radio example. Unresolved instance calls, omitted code,
  conditional branches, name changes at runtime and out-of-order execution
  may affect the main counts in either direction.

The pinned files establish source identity and allow a deterministic
recount. The method counts syntactic references. It cannot infer how
often a loop runs, whether a branch executes, or how much time a call
takes. No notebook was used as a timed workload.

## Compatibility evidence

The 99 spellings cover 2,031 call sites. Of those, 69 spellings at 1,580
sites overlap the package survey. We added [paired examples](../../../checks/public_api/test_tutorial_calls.py)
for all 30 additional spellings at the remaining 451 sites. One is a
private FITS utility. Its inclusion records observed usage without adding
a public stability guarantee.

On the locked CPython 3.12 environment the [combined runner](../../../checks/public_api/README.md)
passed **580 comparisons** for the union of **290 names**. Each case runs
Astropy and compares Rastropy under automatic and forced-reference dispatch.
The [recorded routes](dispatch.json) contain a Rust event in eight automatic
cases, including five of the 99 notebook names. Explicit acceleration
contexts in the timing studies can reach other paths.

The new cases cover examples of complete FITS file contents, failed header
edits, memory-map identity, table independence, warning categories and text,
exceptions, Matplotlib registry restoration, units and numerical outputs.
Address lookup uses an offline fixture. Dask uses the synchronous scheduler.
These examples are empirical checks. They do not prove equivalence for all
arguments or cover every cell, network service, optional dependency,
plot appearance or concurrent access.

## Reproduce

From the repository root, use uv, Git and CPython 3.12. Regenerating the
report and verifying the frozen tables works offline once the project is
installed. The last two commands fetch the pinned public blobs in an empty
cache and repeat the scan without fetching.

```bash
uv sync --locked --python 3.12 --extra benchmark-data
uv run --locked --no-sync python -m docs.benchmarks.development368.report --check
cache=$(mktemp -d)
uv run --locked --no-sync python -W ignore::SyntaxWarning -m docs.benchmarks.development368.collect "$cache" --fetch
uv run --locked --no-sync python -W ignore::SyntaxWarning -m docs.benchmarks.development368.collect "$cache"
```

[Run the comparison and scanner tests](../../../checks/public_api/README.md#including-public-notebooks).
The runtime name-resolution probe uses matching optional dependencies.
Two independent downloads produced identical notebook records.
