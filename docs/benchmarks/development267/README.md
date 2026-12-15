# CCDProc calibration and cosmic-ray cleaning

[Results](REPORT.md) · [Interactive chart](results.html) · [Paired samples](measurements.json) · [Correctness argument](PROOF.md) · [Usage](../../ccdproc-spatial.md)

How much time does a faster spatial median save in an actual CCD reduction?
We used two workloads. The first runs the source already selected for the
[ten-project study](../../workflow-mix.md). The second measures the same
cosmic-ray filter in a calibration pipeline on one observed detector frame
at three scales. The crops overlap. They are not independent observations
or additional projects.

**The guide took 156.33 ms with CCDProc and 45.82 ms with the scope**
in the 31-round follow-up, a ratio of 3.41× with a 95% paired interval
of 3.08–3.72×. The initial seven rounds were inconclusive.

**The full exposure went from 49.71 seconds to 5.17 seconds** with
70,196 flagged pixels. Both stock arms and the candidate followed the
same recipe. On this input the overall ratio was 9.62×. An alternative
that computes just one SciPy median took 27.14 seconds, leaving a
5.25× ratio against that control. The two smaller crops flagged 1,247
and 9,204 pixels. Their larger speed ratios do not extrapolate to the
full detector, whose peak process RSS was about 1.1 GiB in each arm.

The comparison uses the release build from
[73ae498](https://github.com/BowangLan/rastropy/tree/73ae498a2ffd2fdbcf7291efa322c2e98b683ce4)
on Linux x86-64. The Python package in this experiment came from a
local wheel built with uv and Maturin. The [consumer lock](consumer/uv.lock)
pins CCDProc 2.5.1, Astropy 7.2.4, SciPy 1.18.1, NumPy 2.5.5 and
Astro-SCRAPPY 1.3.0. All timing arms used the same environment and data.
After measurement we changed the preflight check on float32 images to
avoid an extra warning on signaling NaNs. The measurements use float64
images. The [replay](replay.py) checks the installed implementation
against the original reference hashes.

## Selected CCDProc guide

`ccdproc_reduction` checks the entire guide file, the
[selected lines 39–339](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
and the extracted Python statements against separate SHA-256 digests.
Every call executes all 31 examples in order in a fresh namespace, including
L.A.Cosmic, median cleaning, overscan correction, trimming, bias and dark
subtraction, flat correction and `ccd_process`. The selected excerpt
does not stack images. It runs only at its original 100 × 232 size.

The source creates random images. Both arms substitute three independent
PCG64 generators spawned from `SeedSequence(20261209143)` for the three
unseeded factories. Each call saves, seeds with 20261210, records and
restores the legacy NumPy generator. The comparison preserves the random
inputs and checks generator state, including that the legacy state stays
unchanged. This tests one reproducible realization of the example.

The observer saves intermediate arrays after each assignment, including
both values of the overwritten `cr_cleaned`. It records dtypes, shapes,
strides, ownership and flags, CCD metadata, masks, units, uncertainty
parent links, WCS class, namespace changes, final memory sharing between
data planes, model parameters, captured streams and log messages.
The 62 serialized observations agree byte for byte. The synthetic example
flags no pixels in the median step. The detector data exercise actual
replacement, and [targeted tests](../../../tests/test_ccdproc_median.py)
cover threshold equality, invalid calls, mask growth and scope restoration.

## Observed Palomar data

The [Astropy CCD reduction guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/index.html)
uses observations from real instruments. We used the Palomar LFC image
`example-cryo-LFC/ccd.043.0.fits` from
[Erik Tollerud and Matthew Craig, 2019](https://doi.org/10.5281/zenodo.3254683)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
[frame.py](frame.py) verifies the archive and the single member. This
repository contains checksums and measurements. The driver fetches the
original pixels separately.

`lfc_cosmicray` takes the first rows and rightmost columns, retaining
32 overscan columns for each size. Medium uses 512 × 544 pixels, large
1,536 × 1,568 and super the original 4,128 × 2,080. The extreme request
must skip because it exceeds the available detector. No image is tiled
to inflate the sample.

The [benchmark](../../../benchmarks/ccd_reduction.py) decodes the FITS
data once to a read-only contiguous float64 plane. Each timed call builds a
CCDData in ADU, estimates deviation, applies the header gain of 1.1 electrons
per ADU, cleans with `mbox=11, gbox=5, rbox=11` at a strict five-sigma
threshold, subtracts row overscan and trims the 32 columns. It checks
both cleaned and trimmed data, masks and uncertainties plus state and log
bytes. All eight observations must match in the scoped and single-filter
comparisons. CCDProc's standard log warning about negative values is
captured separately from Python warnings.

The 5-electron read noise is an example parameter. We use the last 32
columns on every row including row 4,128, one row past the header's
`BIASSEC`. This processing order, choice of overscan and cosmic-ray
parameters define a performance test. They do not establish calibration
quality. A flagged pixel can belong to a star.

## Interpreting the speed ratios

The stock arm and its repeat both run unmodified CCDProc. The scoped arm
includes entering `rastropy.accelerate_ccdproc()`, one native filter and
restoration. The separate `single_scipy` arm measures an alternative
implementation of the observed pipeline. It computes the detection median
once in SciPy and uses it again for replacement. The two original calls
[see the same plane](PROOF.md) on the pinned versions. This control
separates the cost of the second median from the speed of the Rust filter
and other differences in the wrapper. Its comparisons are descriptive
because there is no second single-filter arm.

* Each timing worker first checks parity with zero tolerance and verifies
  dispatch. Preparation, source parsing, imports, FITS decoding and
  archiving are outside the clock. The workload, observation copies and
  scope costs are inside it. Time comes from `perf_counter_ns` with cyclic
  garbage collection disabled during the call. Peak process RSS comes
  from fresh workers and includes setup. Peaks are not allocation counts.
* The original series uses one warmup, seven paired rounds and seed
  20261206 for shuffled arm order. The first guide run failed the A/A
  screen. We retained it and chose one follow-up with two warmups, 31
  rounds and seed 20261215. That changes timing order, leaving the guide
  inputs fixed. The follow-up is a separate test on the same machine.
  Neither series is pooled or discarded.
* Divide the first stock median by the scoped median. Resample paired
  round indices 2,000 times and take the 2.5th and 97.5th percentiles of
  those ratios. A speed verdict requires the two stock medians' ratio to
  be within 5% of unity, an effect larger than both 5% and twice the A/A
  deviation, and an interval excluding unity in the same direction.
  Seven rounds give limited precision, especially on a shared host.
  These intervals quantify resampling variability within one run only.
* We pinned one logical CPU and set numerical thread counts to one.
  The archive includes affinity, versions, build and source identity,
  raw seconds, execution order and hashes of the original reports,
  event journals, manifests and per-output NumPy streams. Extraction
  reads and hashes every array and compares each sample to its journal.
  The public audit recomputes statistics and checks output identities
  from these records. The large binary outputs and machine-specific
  journals stay local. A replay can independently regenerate the products.
* A correct crop or a faster filter earns no project vote. The original
  guide remains below 100× and its observer covers a subset of object
  state. The [project ledger](../../workflow-notes/project-results.json)
  assigns it one of ten engineering weights and no population weight.

## Reproduce

From a clean checkout on Linux x86-64 with uv, Rust, a C toolchain,
`curl` and `taskset`, run the following. The chart check uses Node.
These commands need no CCD images.

```sh
study=docs/benchmarks/development267
uv sync --locked --python 3.12
uv run --locked --no-sync python -B "$study/report.py"
uv run --locked --no-sync python -B -S "$study/proof.py"
node "$study/check_chart.mjs"
uv run --locked --no-sync python -m pytest -q tests/test_ccdproc_evidence.py
```

[run.sh](run.sh) builds a release wheel and installs it outside the main
environment under `benchmark-results`. Use the modes independently.
[tests](upstream.py) runs three installed CCDProc test modules with stock
and scoped calls. In the recorded environment both runs passed 101 tests.
The scoped run performed four native spatial medians and restored its
bindings. [replay](replay.py) regenerates all four distinct sets of
candidate observations and compares them with the saved stock hashes.
[measure](report.py) regenerates both series, all three exposures, the
extreme guard and the reports under a fresh output directory.

```sh
bash "$study/run.sh" tests
bash "$study/run.sh" replay
bash "$study/run.sh" measure
```

Set `CPU` to choose an allowed logical CPU (2 in the recorded run).
To reuse the detector file set `LFC_FRAME` to its absolute path. Otherwise
the driver downloads about 162 MB. Allow several GB for private arrays,
a fresh uv environment and the build. The full run can take half an hour
or more. For an exact source revision use a separate checkout at
`73ae498a2ffd2fdbcf7291efa322c2e98b683ce4` and invoke the driver by its
absolute path in the current checkout from that working directory.
Timing and wheel digests may vary by host.
