# Spectroscopy from SDSS and the IAG solar atlas

[Timing table](REPORT.md) · [Interactive results](results.html) · [Individual rounds](measurements.json) · [Modeling API and correctness argument](../../polynomial-fits.md)

**The complete Specutils quickstart measured 1.19× faster** over
21 warm rounds. Stock Astropy took 338.54 ms and Rastropy took
283.93 ms. The paired 95% interval was 1.11–1.26×. A vectorized
NumPy control took 286.01 ms, with an interval of 0.92–1.11× relative
to Rastropy. This experiment does not identify an advantage for Rust
over that vectorized alternative on the complete guide.

The [earlier profile](../../workflow-notes/specutils-whole-profile10.md)
identified Astropy's derivative wrapper as an expensive part of the
numerical work. This study measures the guide with both plots, an
observed full-spectrum trend fit, and individual Jacobian matrices.
Their clocks overlap. A matrix ratio cannot be applied to the entire fit,
rendering, or a different telescope pipeline.

## What the guide includes

The [selected source](https://github.com/astropy/specutils/blob/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst#L83-L145)
is the Specutils 2.5.0 quickstart in the original
[ten-project selection](../../workflow-mix.md). The
[workload](../../../benchmarks/spectroscopy.py) verifies the complete
file before compiling anything, checks the selected lines and records
a separate digest of the 24 executable statements. All statements run
in order in a fresh namespace. The final equivalent-width expression
uses `eval` to retain its result. The inputs include the original
[SDSS spectrum](https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits)
with 3,827 samples. See [SDSS DR20](https://www.sdss.org/dr20/) for data
access and [SDSS acknowledgements](https://www.sdss.org/collaboration/citing-sdss/)
for attribution.

The driver seeds a temporary Astropy download cache with the verified
FITS bytes. The guide reads the original URL with internet access
disabled in Astropy. The clock includes reading the cached file, creating
the spectrum and units, plotting, `fit_generic_continuum`, normalization,
computing the H-alpha equivalent width and encoding two 100 dpi PNGs in
memory. The original test setup runs between plot blocks. The harness
closes figures at the documented boundaries and restores the unit registry.
Downloads, cold imports, parsing and file-system writes of the plots are
excluded. The [earlier experiment](../../workflow-notes/specutils-exploratory07.md)
had different observation and rendering boundaries.

The five candidate Jacobians used the Rust route. The two controls,
stock and the scoped call returned −14.820138876298415 Å over
6562–6575 Å. We compare 12 products byte for byte. They include the
two PNGs, equivalent width, stdout, stderr, the wavelength and flux
arrays before and after construction and normalization, and a state
record with units, dtypes, shapes, strides, namespace transitions,
axis limits and spectrum component types. Warnings escaping the
source's original warning contexts are checked separately.

## Observed solar spectrum

The [Göttingen IAG solar flux atlas](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/)
and [Reiners et al. 2016, A&A 587, A65](https://ui.adsabs.harvard.edu/abs/2016A%26A...587A..65R)
supply the independent scaling input. The
[visible-band file](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/solar_atlas_V1_405-1065)
contains 4,057,462 samples. The [format](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/ReadMe)
identifies the first column as wavenumber and the second as normalized flux.
The repository stores the hashes and measurements. Input files are downloaded
separately.

Use 32,768 central rows for medium, 262,144 central rows for large and
every row for super. For a sample count `n`, selection starts at zero-based
index `(4057462 - n) // 2`. Scale each interval's wavenumbers to [−1, 1]
for conditioning. Parsing, selection and scaling take place before timing.
The arrays are read-only contiguous native float64. The cuts overlap and
do not represent independent visits. Both extreme requests are recorded
as skips because they would exceed the available observation.

* **Fit** constructs `TRFLSQFitter` and an unweighted cubic Chebyshev model,
  calls the public fitter and computes the residual after subtracting the
  fitted baseline. The atlas is already normalized. This measures a low-order
  residual trend. It does not constitute a physical continuum determination
  or a claim about line strengths. Astropy's warning about linear fitting is
  included in the state. A linear solver can be preferable for this model.
  We keep the requested trust-region method so optimizer diagnostics remain
  comparable. The ten products include the fitted coefficients, residual,
  cost, gradient, final Jacobian, objective values, optimality, active mask,
  covariance and a record of warnings and solver termination.
* **Jacobian** times one call to the same unconstrained derivative wrapper
  on the identical coordinates, with the constraints already synchronized.
  The output is the entire N × 4 matrix. This is a private operation used to
  diagnose the mechanism. It also runs within each fit.

The 262,144-sample fit took 1,252.57 ms in stock Astropy and
71.97 ms with Rastropy, a **17.40×** ratio. The paired interval was
14.55–22.41×. The vectorized alternative took 81.87 ms.

Over all 4,057,462 samples the stock fit took 23.99 s, compared to
4.49 s with Rastropy and 4.54 s with NumPy. The observed ratio of
5.34× is **inconclusive**. The two stock medians differed by 9.6%
relative to the second, above our 5% limit. The NumPy to Rastropy
interval spans 0.84–1.26×. Peak resident memory was 1,808.6 MiB for
stock and 1,400.5 MiB for Rastropy.

One full-atlas Jacobian took 10,084.54 ms in stock Astropy, 98.41 ms
with NumPy and 39.75 ms in Rust. The 253.68× ratio against stock passed
the stability check. The vectorized control accounts for much of that
gain. Rust was 2.48× faster than that control in this isolated comparison.
The fit required two matrices and three objective evaluations. Each of
the ten recorded fit products and the single-matrix result matched across
the three implementations at all sizes.

## First attempt and admission change

[The first build](https://github.com/BowangLan/rastropy/tree/2c00849da0476caa443a6bc1ad8488718b810fe3)
completed the guide and four smaller comparisons. At the full size,
coordinate 2,024,708 is `0x1.13bc000000000p-38`, about 3.92 × 10⁻¹².
The original 10⁻⁸ minimum magnitude caused delegation. The required
native-dispatch check stopped the run before any full-size timing round.
The [first series](first-attempt.json) preserves the five completed
records and the failing gate. The observed coordinate remains unchanged.

The new lower limit is 10⁻¹⁶. We added that coordinate, both signs of
the limit and the adjacent smaller value to the
[differential suite](../../../tests/test_polynomial_fits.py).
[Closed-form checks](../../../tests/test_polynomial_identities.py)
compare against exact rational expansions at a finite grid of arguments.
We reran every case with the same protocol on
[5868e6f](https://github.com/BowangLan/rastropy/tree/5868e6f5dc5e3c81ab07be3d6688331a76fc0676).
Both series are retained separately. The verifier requires all five
common sets of stock and scoped output hashes to agree across builds.

During the second series, the first full-atlas Jacobian process exited
with status 143 during setup for the stock memory measurement. Its seven
[timing rounds](interrupted.json) had finished. The stock arms differed
by 11.6%, outside the stability limit. We repeated the entire case with
the same inputs and settings to obtain a complete run. The verifier checks
that both runs produced identical arrays and used separate timing samples.
Only the complete case appears in the table.

## Measurement rules and limits

Each worker checks stock against Rastropy and a vectorized NumPy control.
The control substitutes a C-order multiplication of Astropy's original
derivative by one for the Python row loop. It verifies the same number
of cubic calls, and restores the original descriptor. The two ordinary
Astropy timings estimate stock variability. Rastropy's scope installation,
restoration and the workload observers are timed. One-time imports and
source validation can be expensive on first use. They precede the measured
rounds. A fresh process per memory arm reports the high-water resident
set, including input loading, imports and setup. Reported RSS therefore
includes resources shared between cases and may be dominated by atlas
parsing on the smaller sizes.

We used one allowed CPU, a single numerical thread, the
[locked Python 3.12 environment](consumer/uv.lock) and a release wheel.
All arms run in the same timing process. Each round shuffles all four
arms with seed 20261215. The guide has two warmups and 21 rounds.
Each solar case has one warmup and seven rounds. Cyclic garbage collection
is disabled during each clocked call. Divide the median of the first
stock arm by the scoped median. The 95% interval uses percentiles of
2,000 paired bootstrap resamples of whole rounds.

A faster verdict requires a stock A/A median ratio within 5% of one,
a speed ratio above one by more than both 5% and twice the observed
A/A deviation, and a lower interval bound above one. The analogous
test in the other direction identifies slowdowns. Remaining results
are inconclusive. A/A intervals can be wide on this shared host.
The NumPy comparison has one control arm and is descriptive. No result
earns a 100× project vote. Only the full guide belongs to the selected
project, which retains one engineering weight and no known population
weight. The finite tests and checks on these spectra do not establish
equivalence of every internal cache or object graph.

## Reproduction

On a clean Linux x86-64 checkout, use uv, Python 3.12, Rust, a C
toolchain, `taskset` and `curl`. Node is needed only for the chart check.

```sh
s=docs/benchmarks/development268
uv sync --locked --python 3.12
uv run --no-sync --locked python -B "$s/report.py"
node "$s/check_chart.mjs"
uv run --no-sync --locked python -m pytest -q tests/test_polynomial_*.py tests/test_spectroscopy_evidence.py
```

[run.sh](run.sh) builds a wheel and installs it under a new ignored
directory. Each of the following commands runs independently.

```sh
bash "$s/run.sh" tests
bash "$s/run.sh" replay
bash "$s/run.sh" stock
bash "$s/run.sh" measure
```

The [upstream tests](upstream.py) run the installed Specutils continuum
and fitting test modules with and without acceleration. All 28 tests
passed in each mode on the locked profile. The scope delegated all
3,155 observed derivative calls and restored the original descriptor.
These tests exercise fallback compatibility. The SDSS guide and the
[direct fit tests](../../../tests/test_polynomial_fits.py) separately
require native execution.

The
[replay](replay.py) regenerates scoped and NumPy products and compares
them with the archived stock hashes. The `stock` mode adds fresh
Astropy outputs. Different fonts, PNG encoders, BLAS or numerical
environments can cause real differences, which the replay reports as
failures. The `measure` command executes all cases, including the two
guard checks. [Extraction](report.py) checks the raw output streams,
manifest digests and recorded sample order before writing the table,
chart and portable archive. The large NumPy files and local journals
remain in the run directory. The archive alone supports numerical
recalculation and digest comparison. It cannot prove that an original
machine event occurred.

Set `CPU` to choose an allowed core (2 in the recorded series). To reuse
files, set `SPECUTILS_GUIDE`, `SDSS_SPECTRUM` and `SOLAR_ATLAS` to their
absolute paths. Otherwise allow about 170 MB for downloads. Allow several
GB for local environments, arrays and builds. Large cases opt into a
3,328 MiB workspace estimate limit. To use the exact measured sources,
invoke this driver's absolute path from a separate clean checkout of
`5868e6f5dc5e3c81ab07be3d6688331a76fc0676`.
