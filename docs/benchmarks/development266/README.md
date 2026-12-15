# Photutils aperture photometry and Gaussian rendering

Read the [timing table](REPORT.md), open the [interactive results](results.html)
locally or inspect [the seven rounds and output digests](measurements.json).
The [API guide](../../gaussians.md) gives runnable examples, the supported
input domain, the arithmetic argument and unresolved parity questions.

The [original ten-project selection](../../workflow-mix.md) includes aperture
photometry. The complete guide took 957 ms with stock Astropy and 824 ms
with the scope. A second stock measurement took 1,053 ms. The stock ratio
of 0.909 failed the stability check. **This gives no qualifying project
speedup.** A much larger gain on an isolated source-density map cannot be
applied to the remaining aperture statistics, file rendering or other projects.

For all 105,783 catalog positions the stock renderer took 63.57 s and the
accelerated renderer took 574 ms. The median ratio was 110.70× with a paired
95% interval of 103.75–148.72×. Peak process memory rose from 162.5 to
247.9 MiB. The batch stores all stamp weights before accumulating them.
The 8,192-source map also cleared the timing screen. The 1,024-source map
and largest single grid failed the stock stability screen.

## What runs

* **Photutils guide.** [The pinned source](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst#L1004)
  describes aperture sums, local background and error calculations. The
  [driver](../../../benchmarks/photutils_aperture.py) checks the guide
  and extracted code hashes before executing anything. It runs the NumPy
  import, all 33 selected examples and the independent plot block in source
  order. The latter uses its own namespace. It saves the plot in memory as
  PNG at 80 and 200 dpi, PDF at 200 dpi and SVG at 80 dpi. The two calls
  that generate model images both take the batch path. Data generation,
  computation, formatting, plotting, byte capture and scope entry and exit
  are timed. Reading and compiling the guide, interpreter startup and initial
  library imports are outside the clock. Each call starts with fresh example
  namespaces in a warm process.
* **SDSS density maps.** The [DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  and [Schneider et al.](https://arxiv.org/abs/1004.1167) supply 105,783
  positions. Medium and large use the first 1,024 and 8,192 rows in file
  order. Super uses every row exactly once. Setup checks the compressed
  file's size and digest, parses all positions, checks bounds and projects
  right ascension and sine of declination to a cylindrical equal-area grid.
  The measured call renders a float64 image with Photutils. Each point
  has unit peak amplitude, σ = 1.1 pixels on both axes and bounding factor 4.
  These are modeled weights. There is no flux calibration, spherical
  smoothing or wrap across the image edges. Overlapping sources accumulate
  in table order.
* **Single grid.** One synthetic elliptical Gaussian is evaluated on each
  pixel. Both grid and catalog use images of 256 × 512, 768 × 1,536 and
  2,304 × 4,608 pixels. The [shared workload](../../../benchmarks/gaussian.py)
  builds the model and inputs before timing and checks the finite output
  array and peak within each call. The extreme requests exercise resource
  limits. Skips supply no timing evidence. These two components carry no
  additional project weight.

## Parity boundary

The stock and accelerated gates run before timing. They require exact
uint8 views of every float64 output and an empty warning list. The guide
compares 28 byte arrays including the transcript, table columns,
background and aperture values, clip bounds, the two generated datasets,
four raw plot files and a serialized observation of namespace transitions,
column order, table metadata, clipping iterations, types, shapes, strides,
units, formatting and writeability. `state` is one array in this count.
The guide uses Agg, a fixed Photutils date provider, an epoch of
2000-01-01 UTC and a stable SVG hash salt on both arms. There is no
post-comparison removal of timestamps or other differing bytes.

This is a controlled experiment. The [natural run](../../workflow-notes/photutils-execution.md)
still records date and artifact differences. Unobserved model, plot,
registry and object state and arbitrary failure paths remain open.
A digest match cannot prove process state, aliasing or all-input equivalence.
[The differential tests](../../../tests/test_photutils_models.py) separately
check failure and warning behavior, input state, independent outputs,
disabled execution, edge cropping and restoring bindings on exceptions.

## Measurements and uncertainty

The measurements used the [clean timed revision](https://github.com/BowangLan/rastropy/commit/bd45c69d64041765328a21935d785e9f53e5347f)
and a release wheel on Linux x86-64, CPython 3.12.16, Astropy 7.2.4,
NumPy 2.5.5, Photutils 3.1.1 and Matplotlib 3.11.2. The CPU affinity mask
contained CPU 2. Numeric thread limits were one. The host was shared and
the CPU was not reserved. Each workload ran in its own timing process with
one warmup of each implementation. Each of seven rounds randomly ordered
two stock calls and one candidate call with seed 20261206. Peak RSS is
the process high-water mark from a separate worker for each arm and
includes setup. Equal peaks can reflect an earlier allocation.

The estimate divides median stock runtime by median candidate runtime.
The interval resamples paired rounds 2,000 times and uses the 2.5th and
97.5th percentiles. The A/A ratio divides the two stock medians. A
difference from 1 above 0.05 makes the measurement inconclusive. A
directional result also needs an interval excluding 1 in the same direction
and a relative change exceeding both 0.05 and twice the A/A deviation.
The short series and shared host limit generalization. All runs remain
visible, including failed stability checks. No correction for comparisons
across tasks or machines is implied.

The [extractor](report.py) checks the archived files' identities, final
timing events, each round's order and times, output manifest, all referenced
NPY files, and equality of the two output trees before exporting a portable
record. The public archive retains hashes, timing samples, both arms'
array digests and RSS observations. The raw journals, NPY payloads and
downloaded inputs stay local. The offline verifier recomputes results from
this record. Re-extracting requires the original run directory.

The [follow-up revision](https://github.com/BowangLan/rastropy/commit/6085d7067f55135c6a1a4690294b3621c8c4b81c)
preserves warnings from invalid model templates, even when catalog values
override them. It also enables grid evaluation on NumPy 2.4.6. Replaying
all seven candidates on the 3.12 profile matched all 34 stock array
hashes. The times above remain attributed to the earlier build.

## Reproduce

Run from the repository root on Linux x86-64 with uv, Python 3.12,
Rust, a C toolchain, curl and taskset. The [consumer lock](consumer/uv.lock)
isolates the imaging stack. For offline analysis of the published results
use an environment with the locked NumPy version. Node is optional for
testing the interactive controls.

```sh
study=docs/benchmarks/development266
uv run --project "$study/consumer" --python 3.12 --locked python -B "$study/report.py"
node "$study/check_chart.mjs"
```

The [runner](run.sh) builds a fresh release wheel, chooses the first
available CPU by default and writes under `benchmark-results`. Use
`CPU=2` if that CPU is available to you. Both replay and timing fetch
the guide and the SDSS data. Replay compares a fresh candidate to the
published stock digests. A different rendering environment can change
file hashes. Measure runs both implementations with the current environment
and regenerates the table and chart in the new results directory. Allow
tens of minutes for the full catalog and several GiB for builds and outputs.

```sh
bash "$study/run.sh" tests
bash "$study/run.sh" replay
bash "$study/run.sh" measure
```

To run the exact timed code, use a separate clean checkout of
`bd45c69d64041765328a21935d785e9f53e5347f` as the working directory and
call `bash /absolute/path/to/the/current/study/run.sh measure`. The script
uses the working checkout for the library and benchmark code, and its own
directory for the consumer lock and analysis.

The [finite sweep](check_consumer.py) matched 800 grids and 96 catalogs
of 27 sources each, covering extreme parameters, overlapping footprints,
edge cases and adjacent floating-point centers. All 57 tests in seven
upstream Photutils datasets modules passed with the scope off and on.
The latter run counted four native images and 129 delegated calls,
including inner evaluations. The test-only overlay pins pytest 9.2.0,
gwcs 1.0.4 and tqdm 4.70.1. Network-based loader tests are excluded.
On CPython 3.11 with NumPy 2.4.6 the 800 grids also matched. Photutils
3.1.1 requires Python 3.12 or newer.
