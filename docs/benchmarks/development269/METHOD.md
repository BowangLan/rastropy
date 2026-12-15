# M17 repeated reprojection protocol

The [upstream Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
uses eight [2MASS](https://irsa.ipac.caltech.edu/Missions/2mass.html)
K-band tiles of M17. The guide computes a mosaic, renders it in a second
namespace and computes another mosaic with background matching. All
three operations transform the same pixel grids. This is a test of
[scoped WCS reuse](../../wcs-reuse.md) on repeated work, including
the first pass. Each new process starts with no cached transforms.

## Selection

| Tier | Input tiles | Pixels per mosaic | Timed workflow |
|---|---:|---:|---|
| Medium | First 2 | 1,995 × 514 | Two coadds |
| Large | First 4 | 2,201 × 943 | Two coadds |
| Super | All 8 | 2,201 × 1,800 | Complete selected example with three coadds |

Medium and large open the original compressed files and use the
resolved M17 center. They run `find_optimal_celestial_wcs` followed
by `reproject_and_coadd` with `reproject_interp`, once each with
background matching off and on. Those cases omit source execution,
survey selection and plots. Overlapping cuts of one field do not add
projects or independent astronomical observations.

Super selects lines 17–305 from the original file, after checking
the entire file against an independent pinned hash. Three header
displays carry the author's skip marker. The other 24 doctest inputs
are compiled in single-statement mode with expression display and
shared state. Two plot blocks execute in a separate shared namespace.
One makes a mosaic and the next renders it to PNG and SVG at 80 dpi
and PDF at 200 dpi in memory. We fix the render epoch and SVG salt.
This is an offline adaptation of the [original project selection](../../workflow-mix.md).
It does not run the Sphinx builder, recreate its entire environment,
test live service latency or execute later examples on the page.

The [input manifest](inputs.json) identifies the complete guide,
the original eight gzip streams and the IRSA image search VOTable.
The 379-byte CDS Sesame result is archived because a live query can
change the request ID, timestamp and latency. Its center is
275.19583333°, −16.17166667°. We seed Astropy's temporary download
cache with it and all eight compressed FITS streams. The PyVO request
must match the original prepared URL exactly. A local transport serves
the same recorded VOTable twice to PyVO. Both source selections must
return the eight original URLs in order. Astropy internet access is
disabled during the run. All roles use the same offline inputs.

## Observations and timing

The [worker](../../../benchmarks/m17.py) compares the shape, strides,
dtype, ownership, writability, finite count and SHA-256 of the full
C-order bytes of each mosaic and footprint. It also records final WCS
headers, resolver position, selected table fields and URLs, warning
categories and text, stdout, stderr, the final NumPy RNG state and,
for the full guide, the three encoded plots and namespace names after
each step. Hash equality assumes collision resistance. Other object
graphs, private WCSLIB state, allocation and exceptions at unobserved
intermediate steps are outside the claim.

The [driver](../../../benchmarks/m17_series.py) runs one serialized
process per arm per round on one allowed CPU with BLAS thread limits
of one. Each tier has three untimed-for-summary initialization checks
(round zero), then seven timed rounds. All six orders of the three
arms appear once in randomized order followed by one seeded order.
Stock and control both use original Astropy imports. The third arm
enters one reuse scope and restores the original methods before its
clock stops. The time includes reading inputs, computation, lightweight
observers and, where present, rendering. It excludes environment setup,
initial imports, verification, download-cache seeding and final hashing.
Cyclic GC is disabled during timing. A fresh seed of 20261215 precedes
each call. Each high-water RSS includes setup and final checks.

Use stock median divided by reuse median and the equivalent stock
to control ratio. Report percentile intervals from 2,000 paired
bootstrap draws of whole rounds with seed 20261215. For consistency
with the [earlier M17 experiment](../../workflow-notes/reproject-m17-whole-timing10.md),
require the complete stock/control interval inside [0.95, 1.05].
Also require the speed ratio to differ from one by more than both 5%
and twice the stock/control point deviation, with the entire speed
interval on that side of one. Otherwise label the comparison inconclusive.
No smaller task or individual transform can earn a project vote.
The two stock arms measure variation. They do not isolate a language
effect from avoiding redundant work.

## Reproduce

Use a clean Linux x86-64 checkout with uv, Python 3.12, Rust and a C
toolchain. Each command creates an independent directory under
`benchmark-results`. Allow several GB of disk space for environments
and builds, at least 3 GiB of available memory, and time for 72 separate
workers for the full series.

```sh
s=docs/benchmarks/development269
bash "$s/run.sh" inputs
bash "$s/run.sh" replay
bash "$s/run.sh" measure
```

`replay` runs a stock and a scoped calculation at each tier.
`measure` saves individual records, a per-sample journal and the
portable summary. Set `CPU` to an allowed core or `M17_INPUTS` to
an absolute path to reuse verified files. Downloads require access to
the source repository and IRSA. A changed file stops the run.

The data come from the Two Micron All Sky Survey, a joint project
of the University of Massachusetts and the Infrared Processing and
Analysis Center at Caltech, funded by NASA and NSF. We used the NASA/IPAC
Infrared Science Archive and the CDS Sesame name resolver at Strasbourg.
