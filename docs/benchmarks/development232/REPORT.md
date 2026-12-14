# FITS catalog reads, edits and saved files

On the original **546,856-row SDSS DR12Q superset**, opening the file,
reading `SDSS_NAME` and closing took a median **507 ms with Astropy and
49 ms with Rastropy**. Reading and blanking every 1,024th identifier and
writing the complete file took **1.406 s and 0.521 s**. Other columns,
headers and output handling remain Astropy work. Output files matched
byte for byte at each size by length and SHA-256.

Seven primary cases passed the exploratory speed check. Two are
inconclusive. **None passed the 100× screen.** All nine A/A intervals
exceeded the specified tolerance. These component results add zero
qualifying projects to the [ten-project comparison](../../workflow-mix.md).
Seven of the ten surveyed packages call `io.fits.open`, but opening a file
does not tell us whether the code decodes text. The [static survey](../development229/SURVEY.md)
and the [API inventory](../../api-inventory.md) have different purposes.

[Using the library](../../fits-text.md) · [Measured times, CPU, memory and intervals](METRICS.md)
· [Interactive comparison](timings.html) · [Behavioral evidence](PROOF.md)
· [Reproduce or audit](REPRODUCE.md)

## What changed

The [profile](raw/dr12.log) attributed 0.997 s of a 1.233 s instrumented
SDSS read to decoding. Profiling selected the work to optimize. The
timing comparison uses fresh unprofiled processes.
[The adapter](../../../src/rastropy/_fits_text.py) calls
[three Rust functions](../../../rust/src/fits_text.rs) for text widening,
validated text writeback, and integer or floating-point parsing of
numeric ASCII fields. It retains lazy field creation, caching, header
handling, scaling and persistence in Astropy. An explicit context allows
original Astropy aliases to reach the code. The local `Table.read` and
`QTable.read` install the scope around the FITS reader automatically.

## Work measured

| Input | Rows | Read names | Edit and save | Read ASCII numbers |
| --- | ---: | ---: | ---: | ---: |
| SDSS projection | 131,072 | 11.12× * | 4.84× | 5.01× |
| SDSS original binary file and derived numeric table | 546,856 | 10.37× | 2.70× | 5.55× |
| ZTF derived catalogs | 2,475,295 | 52.56× | 14.92× | 4.87× * |

The asterisks indicate inconclusive estimates. Ratios divide Astropy's
median elapsed time by Rastropy's. Identical Astropy calls yielded ratios
of 0.937 for the medium names and 0.94993 for the largest numeric read.
Both miss the specified 0.95 minimum. The largest apparent gain, 52.56×
for two ZTF fields, has a broad 27.73–86.85× paired interval. A change
in source, field count, record size and identifier width prevents
inferring a scaling law from these three catalogs.

* **Names** opens the binary file, accesses `SDSS_NAME` or both
  `OBJECT` and `BAND` and closes the HDU list. Arrays survive closing.
* **Edit and save** also blanks identifiers at offsets 0, 1024, 2048
  and so on, and overwrites a separate local FITS file. The original
  input digest stays fixed. Close is included. There is no fsync or
  claim of physical storage durability.
* **Numbers** opens a FITS ASCII `TABLE` projection and gets all
  three fields, including Fortran scientific notation. This differs
  from an ordinary binary numeric read, which stays in Astropy.

A separate paired control used `character_as_bytes=True` and a NumPy
cast for each identifier field. This produced the same column bytes
and layout here but left the FITS Unicode cache empty. Relative to this
control the scoped calls measured 3.57×, 2.58× and 13.78× in order.
Code that only needs bytes can avoid Unicode entirely.

## Sources and layouts

[SDSS DR12Q](https://www.sdss4.org/dr15/algorithms/boss-dr12-quasar-catalog/)
and the [catalog paper](https://arxiv.org/abs/1608.06483) describe the
quasar release. The superset contains candidates across classifications.
The large binary case reads the unchanged 115,951,680-byte file with
23 columns and 212-byte rows. The smaller binary table takes its first
131,072 entries with six fields. These two inputs overlap. A first
attempt to prepare the smaller file changed trailing spaces in short
names. The [failed check](raw/prepare-first.log) led to preserving
the original fixed-width bytes in [prepare.py](prepare.py).

The largest row count uses [ZTF DR24 visits](../development230/REPORT.md#data-and-outcomes)
from one real light-curve row group. It retains the 2,475,295 visits
in order, including 435,116 quality-masked visits. The binary table
represents object IDs as decimal text, assigns `g` or `r` using the
[filter definitions](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf#page=17)
and includes both photometry arrays and a mask byte. At 26 bytes
per row this file is smaller in bytes than the original SDSS file.
The three numeric projections store key and class or filter as `I17`
and `I3`, and `Z_VI` or magnitude as `D16.8`. That conversion rounds
the mantissa to eight decimal places, and this projection omits masks.
The comparison concerns parsing those exact files. [All six identities](inputs.jsonl)
are fixed. No rows were duplicated to increase size.

## A downstream check

[Gammapy 2.2](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/catalog/fermi.py#L2082-L2147)
reads [NASA's Fermi LAT 4FGL-DR4 catalog](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/14yr_catalog/)
with byte columns. The [route probe](fermi.py) compared all 79 main
columns of the 7,195 sources, extended sources and history, position
bytes, energy edges and three source lookups. The scoped case agreed
with the reference and recorded no native call. Requesting Unicode
in a separate `Table.read` used 15 native conversions, including
through the local automatic route. Both Unicode observations agreed
with the corresponding Astropy reference.

A [supplementary experiment](consumer-design.md) timed catalog construction
and positions (0.987×), a direct default table read (0.959×) and the
Unicode read (1.485×). **All three are inconclusive.** The first two
intervals include one. In the last case, the two reference medians
differed by over 10% on the A/A ratio. These comparisons measure a
catalog input, separate from the Gammapy spectral analysis recipe.

## Measurement limits

The [primary plan](design.md) and [checksums](raw/plan.sha256) precede
timing. The [driver](../../../benchmarks/fits_text.py) ran on Linux
x86-64, AMD EPYC virtual CPU, CPython 3.12.16, Astropy 7.2.4 and NumPy
2.5.5. Each case used a single process on CPU 2, single-thread settings
and a warm file cache. Validation ran concurrently on another CPU.
The [supplementary plan](raw/consumer.sha256) came after the main study
and used one process without the simultaneous full suite.

Every primary case has one warmup per role and all six order permutations
of Astropy, a second identical Astropy call and scoped Rastropy. Alternate
controls use six additional alternating pairs after two warmups per case.
The [journals](raw/) retain 162 primary, 36 alternative and 54 supplemental
timed calls plus warmups. There were no timing retries or excluded samples.
Explicit garbage collection and post-call checks are outside the clocks.
All clocks cover scope entry and exit for the scoped role.

The [analysis](verify.py) resamples whole rounds 10,000 times with
replacement, seed 232, taking percentile intervals of median ratios.
Exploratory changes require an A/A point estimate within 5% of one,
a change larger than both 5% and twice the control deviation, and a
speed interval excluding one. The stricter screen requires a speed
interval lower bound of 100 and the whole A/A interval in [0.95, 1.05].
Six rounds give limited resolution. A/A drift, shared hardware, cache
state, multiple comparisons and input selection limit extrapolation.
No population weighting or proof of general speed follows.
