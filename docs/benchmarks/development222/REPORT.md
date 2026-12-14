# Converting exposure timestamps and measuring a solar flare

**Both builds reproduced the GOES-15 peak at 2011-06-07 06:41:24.119 UTC.**
All 42,177 timestamps and both X-ray flux arrays agreed exactly with the
unmodified SunPy and Astropy result. The maximum XRS-B sample was
2.5554 × 10⁻⁵ W/m². This is the sample maximum of the supplied file.
No background subtraction, flux recalibration or flare classification
is implied.

The corrected wheel took a median 112 ms to read the FITS file, construct
the SunPy series, convert its time index and find the peak. The two Astropy
baselines took 990 and 909 ms. They differed by more than 5%, which makes
the 8.82× estimate **inconclusive** by the rule set before timing.
Reading just the time index took 1.67 ms against 439 and 401 ms. That
estimate also failed the stability check. The first build passed both
screens, measuring 7.74× for the file-to-peak workflow and 274.85×
for the index alone. The latter ratio cannot be applied to the whole
workflow.

[All medians, controls and intervals](METRICS.md) ·
[Interactive comparison](timings.html) · [Parity and gaps](PROOF.md) ·
[Machine-readable audit](AUDIT.json) · [Usage](../../time.md)

## Why this workflow

The [Astropy paper](https://arxiv.org/abs/2206.14220) and
[official time guide](https://docs.astropy.org/en/stable/time/index.html)
give context for the two-part time representation. The
[downstream code survey](../development218/DIRECT.md) found 32 direct
calls to Time across three of the ten selected projects. The number of
calls that pass compatible NumPy arrays is unknown.

The [SunPy GOES example](https://docs.sunpy.org/en/stable/generated/gallery/time_series/goes_xrs_example.html)
motivates analyzing an X-ray time series. The
[SunPy 8.0.1 FITS reader](https://github.com/sunpy/sunpy/blob/v8.0.1/sunpy/timeseries/sources/goes.py)
constructs an index using ISOT strings. Its
[time property](https://github.com/sunpy/sunpy/blob/v8.0.1/sunpy/timeseries/timeseriesbase.py)
converts that index to an Astropy Time. Both operations are inside the
file-to-peak measurement. Existing imports keep working through a temporary
scope. The benchmark uses the
[registered sample](https://github.com/sunpy/sunpy/blob/v8.0.1/sunpy/data/_sample.py)
and pins the [original FITS file](https://github.com/sunpy/data/blob/main/sunpy/v1/go1520110607.fits)
with its Git LFS object ID and size. The local measurement omits network
downloads and plotting.

This is adjacent evidence. The ten-project [workflow mix](../../workflow-mix.md)
already specifies solar differential rotation for SunPy. Neither the index
nor this flare measurement supplies another project vote. Qualification
remains **0 of 10** against a target of 9. A ten-project engineering panel
cannot establish what fraction of all astronomers use a workflow.

## What changed

[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/formats.py)
converts datetime64 values to bytes and parses their calendar fields.
The [Rust implementation](../../../rust/src/time_input.rs) starts from
integer ticks and uses measured ERFA UTC day lengths. The
[Python wrapper](../../../src/rastropy/time/__init__.py) retains the
reference format checks, state machinery and fallback. It also restores
the C parser for ISO, ISOT and YDAY. Astropy selects it by looking
in the immediate format class dictionary. The earlier subclasses
inherited the attribute but silently took the Python path. The
[old](raw/prior.log) and [new](raw/current.log) three-call diagnostics
are exploratory evidence only.

Upstream tests then exposed a separate defect when a saved registry was
cleared and restored. The [final wheel](fixed/) corrects that behavior.
The two builds have the same native binary and differ in one Python
module. The [auditor](verify.py) checks every package file and both
source distributions. The original source distribution was independently
rebuilt, reproducing all 52 package files. The final archive retains the
same version number, so use the artifact digests when distinguishing them.

## Measurement design

* The installed release wheels use CPython 3.12.16, NumPy 2.5.5,
  Astropy 7.2.4 and PyERFA 2.0.1.5 on Linux x86-64. The solar environment
  adds SunPy 8.0.1 and pandas 2.3.3 through a [separate lock](sunpy/uv.lock).
  Each process uses one pinned CPU with numerical thread limits of one.
  The first simulations used CPU 0, the first solar runs CPU 1 and
  corrected timings CPU 2. Other cores were busy with tests and benchmarks.
  The host was shared and performance was variable.
* A pre-timing exact comparison precedes one warmup and seeded randomized
  paired rounds. Each round includes Astropy twice, Rastropy and a
  vectorized ERFA alternative. Ratios divide the two medians. Intervals
  resample whole rounds with replacement 2,000 times and take the
  2.5 and 97.5 percentiles. They describe within-run variation.
* The two Astropy medians must agree within 5% by the unrounded ratio.
  Require at least five rounds and a change exceeding both 5% and twice
  the observed baseline deviation. The interval must exclude 1× in the
  claimed direction. A 100× pass also needs its lower bound at least 100.
  All unstable rows are retained. There was no retiming to obtain a pass.
* [Index and flare](fixed/goes.py) use 31 and 13 rounds respectively.
  Index starts with a resident SunPy series. The other run includes local
  file I/O with warm OS caches. Scope entry and exit are timed each call.
  The direct control converts the pandas index using ERFA and builds a
  Time. Array hashing and comparison happen outside the clock in every
  sample. The first diagnostic launcher stopped before timing because it
  referenced a lazy extension before importing it. The corrected driver
  imports the extension explicitly.
* [Simulated exposure clocks](../../../benchmarks/time_input.py) use
  100,000, 1,000,000 and 4,194,304 sorted, jittered nanosecond timestamps,
  spanning four UTC dates around the December 2016 leap. The generator
  includes the final nanosecond before the next midnight, midnight and
  one nanosecond after. Timing covers Time construction through extraction
  of the two JD arrays. The specialist control produces arrays directly.
  The first build has 15, 9 and 7 rounds. The corrected build has 15 and
  9 rounds for the first two tiers. The largest timing belongs exclusively
  to the first build. The [untimed replay](fixed/replay.py) checks all
  5,294,304 positions on each public route against the saved reference.
  The harness measures peak RSS for each library in a fresh process.
* The [auditor](verify.py) checks the package identities, input digests,
  event chronology, shuffled role order, output bytes, metadata, physical
  bounds, bootstrap intervals and test totals. The
  [46 negative tests](test_verify.py) challenge those checks. See
  [the contract](PROOF.md) for the remaining proof obligations.

## Results and unresolved state failure

On one million simulated timestamps the corrected build took 61.5 ms
against 11.49 s. The 186.77× point estimate passes the stability rule.
Its interval of 55.80–236.13× does **not** establish a 100× lower bound.
The earlier build took 291 ms against 51.71 s on the super tier, a
177.58× ratio with a 142.78–225.33× interval. Its peak process memory
was 300 MiB against 803 MiB. These measurements apply to constructing
times from arrays. FITS loading, fitting and other application stages
have different costs.

All 147 Rust tests, 653 focused Python tests on the updated tree and
26 selected upstream tests on each side passed. The [first integrated
run](raw/full.log) passed 11,393 tests and 389 subtests. The
[corrected wheel](raw/fixedfull.log) passed 11,396 tests and 389
subtests with **one failure**. The four added tests cover copying the
format registry.

The failure was the time-series fault-injection test
`test_exception_cleanup_preserves_guard_error_in_isolated_fault_injection[False]`.
It preserved the exception, then differed at byte 22 of the native
floating-point state key. The [separate guard run](raw/guard-fixed-install.log)
failed the same byte comparison in two other cases. All 19 isolated
guard tests passed on the first build.

In 128 [diagnostic repetitions](cleanup.py) per build, the first build
showed no failures. The final build had three after-state differences
and one failure creating a nonzero starting state. The [raw records](raw/cleanup-fixed-install.json)
retain all observed differences. The time-series guard and native extension
were byte-identical between builds. A [standalone C control](fenv_control.c)
on this host showed x87 history changes in 437 of 1,024 trials across
an integer loop without any Python imports. All 1,024 immediate captures
and both explicit restoration groups agreed. This shows the history can
vary independently. It does not isolate the cause of the failed tests.
The state obligation remains open. No field was dropped from the
comparison. Strict verification therefore exits with status 1.

## Reproduce

Run from the repository root. The standard audit recomputes the results,
including the failure, on the locked NumPy environment with extended
precision. The strict check additionally requires the test runs to pass.

```sh
o=docs/benchmarks/development222
(cd "$o" && sha256sum --quiet -c SHA256SUMS)
uv run --locked --no-sync python -B "$o/verify.py"
uv run --locked --no-sync python -B -m pytest -q "$o/test_verify.py"
uv run --locked --no-sync python -B "$o/verify.py" --require-green
```

To run the [standalone example](../../../examples/goes_flare.py)
on Linux x86-64 with the archived CPython 3.12 wheel, use a separate
SunPy environment. The first command may download the locked packages.
Both example invocations use only the bundled observation.

```sh
o=docs/benchmarks/development222
export UV_PROJECT_ENVIRONMENT="$PWD/benchmark-results/goes-example"
uv sync --project "$o/sunpy" --locked
uv pip install --python "$UV_PROJECT_ENVIRONMENT/bin/python" --no-deps "$o"/fixed/*.whl
uv run --project "$o/sunpy" --locked --no-sync python examples/goes_flare.py --astropy
uv run --project "$o/sunpy" --locked --no-sync python examples/goes_flare.py
```

For new scaled runs use [the standard harness](../../benchmarks.md#numpy-timestamps-and-solar-flare-data).
The original [campaign](campaign.py) and [corrected campaign](fixed/campaign.py)
record CPU assignment, seeds, timeouts and command lines. They expect the
recorded staging paths and refuse to overwrite trials. The supplementary
[SunPy script](fixed/goes.sh) and [driver](fixed/goes.py) use the same
staged package. To recreate those inputs in a fresh workspace, extract
[sources](sources.tar.gz) into `benchmark-results/time222/fixed`, replace
its `src/rastropy/time/__init__.py` with the corresponding file from the
[corrected distribution](fixed/rastropy-0.13.0.tar.gz), install the corrected
wheel with `uv pip install --no-deps --target benchmark-results/time222/fixed-install`
and the wheel path, then create the locked solar environment at
`benchmark-results/time222/sunpy-env`. The historical full-suite shell
commands also depend on the separate Kepler fixture and Lightkurve
environment identified in [the launcher](fixed/full.sh).
