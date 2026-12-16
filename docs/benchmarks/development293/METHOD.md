# Kepler-69 timing protocol

Use the first 2, first 5 and all 17 quarters of [the same MAST light
curves](../../../benchmarks/kepler_clipping.py) used for the
[Lightkurve comparison](../development272/README.md). The series overlap.
This separate change-point analysis carries no project vote. The
[example](../../../examples/kepler_blocks.py) selects finite time, flux
and positive finite errors with zero SAP quality flags. Divide by each
quarter's median corrected flux, subtract one and express in ppm. Scale
the errors by the same positive factor. Fit a single model across gaps.
This is a reproducible workload. Intervals across gaps and instrumental
changes need scientific interpretation.

## Protocol fixed before public timings

* Each tier runs on one logical CPU under Linux with single-threaded
  numerical libraries. Load both libraries before timing. Use a release
  extension and the uv lock. Verify the input files before and after
  measurement. Cache state is warm. Downloads, imports and builds are
  excluded. A process peak RSS reading is cumulative across arms.
* Check dispatch and input state once outside timing. Run a discarded
  warmup triplet followed by two cycles of all six arm permutations.
  The arms are stock Astropy (A), a second stock call (B) and the same
  Astropy function under `accelerate_bayesian_blocks()` (C). Each
  operation starts with new arrays from disk. Include scope entry and
  exit. Use the same process and verify restored model bindings.
* Measure wall and process CPU nanoseconds. Primary wall time spans
  FITS reading, cuts, normalization, segmentation and writing a new
  ECSV file. Separately time the nested fit. File creation includes
  closing the file, with no explicit fsync. Check warnings, array states
  and SHA-256 of the ECSV bytes after timing. Any divergence rejects
  the measurement. Preserve every slow sample.
* Report per-arm medians and the median of paired ratios A/C and A/B.
  Resample 12 whole rounds with replacement 10,000 times, NumPy
  default_rng seed 2932026. Use percentile intervals at 2.5 and 97.5%.
  Require the entire A/B interval inside 0.95–1.05, an A/C median
  above 1.05 and a lower endpoint above one for a gain. Require that
  endpoint at or above 100 for a 100× result. Apply the same calculation
  separately to each timing. These intervals describe within-job noise,
  with an assumed exchangeability of rounds. Host, workload selection
  and serial correlation remain sources of uncertainty.
* The optional smoke test runs only the first quarter, one triplet and
  no timing inference. All three published sizes have 39 operations each.
