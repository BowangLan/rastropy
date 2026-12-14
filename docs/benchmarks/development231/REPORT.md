# ECSV catalog reads and round trips

For a masked catalog of **131,072 rows**, writing a file and reading it
back took **60.5 ms with Rastropy versus 7.64 s with Astropy**. The
median ratio was 126.3×, with a 95% interval of 81.6–141.4×. At
524,288 rows, the same operation took 339 ms versus 32.72 s, or 96.4×.
Reads alone measured 25.9× and 22.6× at these sizes.

At **2,475,295 observations** the read took 0.722 s versus 11.99 s
and the write/read cycle took 2.09 s versus 142.11 s. Both comparisons
are inconclusive under the predeclared control rule. The two identical
Astropy runs had ratios of 0.872 and 0.948 respectively, outside the
0.95–1.05 range. All six cases missed the strict 100× screen. Every
lower speed bound was below 100× and every A/A interval extended
outside the stability window.

[Usage](../../ecsv.md) · [All timings](METRICS.md) · [Interactive chart](timings.html) ·
[Proof and limits](PROOF.md) · [Replay](REPRODUCE.md) · [Raw data](raw/) ·
[Machine-readable audit](AUDIT.json)

## Survey data

The [ZTF DR24 light curves at IRSA](https://irsa.ipac.caltech.edu/cloud_access/index.html)
supply 2,475,295 actual observations in the first Parquet row group of
order 3, pixel 558, part 0. [Preparation](../development230/input.py)
retains every visit to an object with at least one usable measurement.
For this study that means finite hmjd, mag and magerr, positive magerr
and zero catflags. The same mask marks unusable visits in the binary32
mag and magerr columns, with units of magnitudes. Two integer columns
hold object and filter IDs. Smaller cases take prefixes in source order.
The three samples overlap and represent one use case.

| Visits | Masked | File size in bytes |
| ---: | ---: | ---: |
| 131,072 | 14,898 | 4,915,994 |
| 524,288 | 71,767 | 19,488,167 |
| 2,475,295 | 435,116 | 90,441,349 |

[Astropy's ASCII ECSV guide](https://docs.astropy.org/en/stable/io/ascii/ecsv.html)
describes the format and mask conventions. This benchmark uses default
empty fields. The earlier [export study](../development230/REPORT.md)
also tests the separate data and mask convention. Each input file must
match the saved reference digest from that study.

## Where the time goes

In the [instrumented 131,072-row reference read](raw/baseline.log),
the splitter spent 0.780 s including calls to process individual values
out of 1.583 s total. The uninstrumented call took 0.546 s. The Rust
decoder operates directly on the acquired text. It can scan compact
numeric rows and create typed vectors in one pass. Other eligible rows
go through the more general CSV and scalar parser. Astropy still
performs file handling, header parsing, metadata and table construction.

## Method and limits

The [primary plan](design.md) and [file identities](raw/plan.sha256)
precede measurements. Each [worker](../../../benchmarks/ecsv_io.py)
used the original `astropy.table.Table` for all three roles. Two called
Astropy unchanged. The third included entering and leaving
`rastropy.accelerate_ecsv()`. A read opens a local file with
`format="ascii.ecsv"`. A cycle overwrites a local file and immediately
reopens it. This measures warm filesystem behavior without a durability
barrier. Extraction, correctness checks and explicit garbage collection
are outside the timed spans. The gains in the cycle include the
[existing accelerated writer](../development230/REPORT.md).

Each worker ran three balanced orders, covering all six permutations
between them. One warm cycle per role used 8,192 rows. Full candidate
preflights checked Rust dispatch. Every timed call checked metadata,
data and mask hashes, input state, class, file digest and reader trace.
Warnings were errors. All 108 primary timing records are retained.
Each point estimate divides median wall times. The paired 95% bootstrap
uses 10,000 draws with seed 231, sampling three rounds with replacement
inside each worker. CPU times and high-water memory appear in
[the measurement tables](METRICS.md). Both workers shared a host with
test and rebuild jobs on a third CPU. Staggered starts reduce simultaneous
memory peaks. Affinity cannot isolate memory, filesystem or host load.

An exploratory gain requires a control ratio within 5% of one, a change
larger than both 5% and twice the control deviation, and an interval
excluding one. The strict screen requires the complete A/A interval
inside 0.95–1.05 and the lower speed bound at or above 100×.
These are descriptive intervals from six rounds on one machine.
They omit variation across machines, fields, releases and workloads.

## Other ECSV engines

[Astropy also offers other engines](https://docs.astropy.org/en/stable/io/ascii/ecsv.html)
through the separate `Table.read(format="ecsv", engine=...)` interface.
The [follow-up plan](controls.md) compares one compute thread and one
I/O thread in PyArrow 23.0.0 with the scoped Rust reader on the same
files, warmed and alternated in six pairs per size.

| Visits | Astropy with PyArrow | Scoped reader | PyArrow time ÷ scoped time | 95% interval |
| ---: | ---: | ---: | ---: | ---: |
| 131,072 | 39.53 ms | 27.56 ms | 1.43× | 1.31–1.62× |
| 524,288 | 147.45 ms | 99.36 ms | 1.48× | 1.31–1.75× |
| 2,475,295 | 631.98 ms | 552.45 ms | 1.14× | 1.05–1.32× |

The [engine checks](engines.py) found matching visible values, underlying
data, masks, units, data types, class and layout for both readers. One
diagnostic read per size through the `io.ascii` engine also matched.
The pandas 2.3.3 engine matched the visible values and masks but changed
data beneath both magnitude masks at every size. These are separate
comparisons using a different API and a separate dependency environment.
They have no identical-code control and do not enter the strict screen.
The large ratios against `ascii.ecsv` should not be applied to a project
already using PyArrow.

## Public consumers

The [six checks](pipelines.py) use real imports from Specutils 2.5.0,
Gammapy 2.2 and Photutils 3.1.1. Their [journal](raw/consumer01.jsonl)
matches the unmodified reference in all six examples without warnings.
Only the DESI example used both Rust paths.

* [Specutils Spectrum](https://specutils.readthedocs.io/en/stable/spectrum.html)
  reads an ECSV representation of a real DESI target, 39627866878511337,
  from the package's `coadd-sv3-dark-26065.fits` fixture. We select
  B below 5,780 Å, R up to 7,570 Å and Z from 7,570 Å. We keep finite
  flux, finite positive inverse variance and zero mask, deriving a standard
  deviation from inverse variance. This yields 7,746 original wavelength
  samples. A second example uses 3,827 pixels from the saved
  [SDSS](https://www.sdss.org/dr20/data_access/get_data/) spectrum.
  The checks compare file bytes, wavelengths, fluxes, uncertainties,
  units, masks and a subsequent three-pixel slice.
* The [Gammapy data collection](https://github.com/gammapy/gammapy-data)
  supplies 2HWC and 3HWC. The checks compare 40 and 65 catalog entries,
  respectively, including every column, endpoints and positions.
* Photutils renders the noise-free four- and 100-source model images.
  Pixel bytes, shapes, peaks and sums match. These examples include
  very small source lists.

A [separate timed run](spectra.py) starts with an extracted Astropy
table and ends with the loaded spectrum, including file overwrite and
scope overhead. It excludes FITS extraction and downstream fitting. In
six balanced rounds the DESI median fell from 108.1 to 19.2 ms, a
5.64× ratio. Its A/A ratio of 0.938 makes that comparison inconclusive.
On the smaller SDSS example both operations fell back to Astropy.
The scoped median **increased from 44.47 to 49.90 ms**. The speed ratio
was 0.891× with a 95% interval of 0.552–0.999×, an exploratory slowdown
on this host. The guard can inspect a small file before delegating.
The experiment cannot isolate that cost from other runtime variation.

## Validation record

The [evidence checks](raw/final-audit.log) passed 53 audit tests and four
post-read scenarios. The [replay tests](raw/replay-tests.log) passed five more.
The packaged build passed 14,557 project tests, 389 subtests and 167
Rust tests. The [project run](raw/complete.log) emitted 11 warnings.
Astropy's upstream ECSV test selection passed 1,010 tests with and
without the scope. Some exercise delegation. The
[post-read scenarios](test_transitions.py) check mutation, failed lookups
and serialization. See [the evidence boundaries](PROOF.md) for scalar
tests and unproved assumptions.

[Initial](raw/first.log) and [subsequent](raw/second.log) development
failures exposed test expectations about embedded NULs during filename
probing, gzip suffix inference and the default fill policy of retained
readers. The final tests check these reference behaviors explicitly.
[Initial parser](first.rs.txt) and [profiling](raw/breakdown.log) records
are development evidence only. The measured wheel and its independently
rebuilt source distribution matched on [60 installed files](raw/rebuild.json).

## Coverage

A [scan of ten public packages](../development230/raw/incidence.json)
found four literal ECSV reads and no literal ECSV writes in 1,060 files.
Dynamic arguments and implicit formats escape that filter. These examples
cannot measure the fraction of astronomers using ECSV. The
[workflow mix](../../workflow-mix.md) remains at **0 of 10** complete
project speed qualifications, with nine required. The [API inventory](../../api-inventory.md)
still counts 34 guarded, 18 partial and 51 reference entries among
103 selected names. `Table.read` already had a guarded path for other
formats. The results give no estimate of 90% population coverage.
