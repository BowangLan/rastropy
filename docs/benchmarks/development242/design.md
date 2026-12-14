# Six-exposure detector stack experiment

## Data and workflows

Use the six bias frames numbered 001–006 from the
[Palomar LFC release by Tollerud and Craig](https://doi.org/10.5281/zenodo.3254683)
in order. Verify the six [file hashes](../development236/inputs.json).
Use upper-left 256 by 256 and 1,024 by 1,024 pixel crops and the entire
4,128 by 2,080 pixel detector, including the overscan region. These are
overlapping inputs. They contain 393,216, 6,291,456 and 51,517,440 samples.
No source rows are replicated.

Use a one-pass two-sigma cut on both sides. A cut of three standard
deviations would reject no finite samples in exact arithmetic with six
frames and the population standard deviation. We choose two for the
benchmark. This is a test of the reduction step, with no recommendation
to use these thresholds or the full untrimmed output for science.

For each call independently perform these operations.

* **Clip.** From a previously assembled float64 cube, construct
  `SigmaClip` and call it with axis zero, masked output, `copy=False`
  and returned bounds. The clipping object, method calls and scope
  lifetime are inside this clock.
* **File.** Use `CCDData.read` with ADU as the unit on all six original
  FITS files, apply the crop and run `ccdproc.combine` with average
  combination, clipping enabled, the stated thresholds and
  `mem_limit=400000000`. Materialize data, uncertainty and output mask.
  This clock includes scope entry and exit on the scoped calls.
  **Combine** is a nested clock from the end of loading the six images
  to the end of the file call. No file output, startup time, digest
  checks, explicit garbage collection or downloading is timed.
  Local files may be cached. Smaller inputs still open all six files.

The six roles are indexed in this order.

| ID | Case | Configuration |
|---:|---|---|
| 0 | default | Original CCDProc with its default NumPy masked mean and standard deviation callbacks |
| 1 | control | Same as 0 |
| 2 | scoped | Same as 0 in `rastropy.accelerate_sigma_clip()` |
| 3 | named | Original with the explicit strings `mean` and `std`, using Astropy's compiled implementation |
| 4 | repeat | Same as 3 |
| 5 | compiled | Same as 3 in `rastropy.accelerate_sigma_clip()` |

CCDProc's two configurations should produce identical science data.
For standalone clipping compare the full recorded state within each
configuration. Astropy exposes different bound shapes and object state
between configurations. Treat the comparison to the other configuration
as an algorithm choice only. No timing on a configuration that does
not match its reference during qualification.

## Admission and measurements

The untimed stock process must have no imported Rastropy modules.
Check all outputs against [independent integer and floating calculations](oracle.py)
and require scientific digests and the recorded before/after properties
to match in the [separate scope check](raw/gate.jsonl). Audit the six
FITS normalization warnings, input frames and metadata, bound values and
masks, aliases, cache observations, uncertainty link, master plane,
method restoration and empty dispatch in original calls. Warmup traces
must show one native clip for the standalone cube plus one for every
CCDProc tile when accelerated. Trace collection is disabled during timing.

Use the [pinned CCDProc environment](consumer.toml.txt), CPU affinity
set to logical CPU 2 and numerical thread pools limited to one. Use one
process per phase, no concurrent test or build jobs from this study during
measurement. Retain every trial in an exclusively created journal.
Perform one warmup per role and input. Run 12 rounds per input, with
the sequence 0,1,5,2,4,3 rotated by adding the zero-based round number
plus twice the zero-based input index, modulo six. Each block of six
rounds uses each position equally and has each ordered pair as immediate
neighbors once within rounds. No automatic retry or outlier removal.

For each clock calculate ratios of medians and 95% percentile intervals
using 10,000 resamples of entire rounds with seed 242. Compare 0/2 and
3/5, with 0/1 and 3/4 control ratios. Also report 3/2 (compiled Astropy
versus accelerated callbacks). Report a directional result for each
same-configuration comparison only when the control point lies within
0.95 to 1.05, the speed ratio differs from one by more than 5% and more
than twice the control deviation and its interval excludes one.
For the strict 100× criterion require a lower interval limit of at
least 100 and the entire corresponding control interval in [0.95, 1.05].
Capture process CPU time for the file clock and cumulative peak RSS.

This measures a recurring CCDProc task. It cannot qualify a full CCD
reduction recipe with calibration, mask and uncertainty propagation.
The three sizes, two configurations and three clocks add zero independent
votes to the [ten projects](../../workflow-mix.md).
