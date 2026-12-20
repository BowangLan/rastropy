# Can short light curves be screened faster without changing which signals are found?

[Example detector](../../../examples/sparse_survey.py) · [NEOWISE example](../../../examples/neowise_blocks.py) · [Numerical case](PROOF.md) · [Protocol](study.py)

The primary experiment compares two million **simulated** single-band
time series. Measure the whole screening step, the separate cost of fitting
and the scientific consequences of choosing a population. Stock Astropy
and the accelerated function must agree on every edge and detection,
including missed signals. We use an observed visit cadence and formal
errors from one galaxy. None of the simulated signals is a discovery.

## Observing template

The [Flaires study](https://www.aanda.org/articles/aa/pdf/2025/03/aa51340-24.pdf#page=4)
uses visit-level infrared measurements and an explicit point-measure
prior in equation 3. Its [correction](https://www.aanda.org/articles/aa/pdf/2026/08/aa61646e-26.pdf)
concerns later blackbody fits. Our simplified grouping, cuts and
detector differ from the published selection. We do not infer its rate,
completeness or total compute cost from these tests.

We selected SDSS J010320.39+140152.5, named in the correction, before
running this benchmark. [NASA/IPAC IRSA](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/)
provides the [NEOWISE-R Single Exposure Source Table](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html).
Use a two arcsecond cone at 15.8349583333°, +14.03125°, J2000.
The [Gator query and normalization](neowise.py) keep 11 fields, sort by
date and position and drop server-generated headers. The [frozen
CSV](neowise.csv) contains 288 catalog rows. Repeat the
[query](https://irsa.ipac.caltech.edu/docs/howto/gator_prog_interface.html)
with `uv run --locked python -m docs.benchmarks.variability.neowise`.

Require positive frame quality and image quality factor, no flagged
artifact, photometric quality A in the selected band and both magnitude
and positive uncertainty. Split where consecutive accepted times differ
by more than 60 days. Average times arithmetically. In units of the flux
of a magnitude-12 source convert m to `10**(-0.4*(m-12))`, propagate
the magnitude error to first order, and combine with inverse variance
weights. Use the formal error of each weighted mean. Ignore correlations
and extra visit scatter. Each band retains 277 exposures and 22 visits.
The two band masks differ. Run the actual measurements with

```sh
uv run --locked python -m examples.neowise_blocks docs/benchmarks/variability/neowise.csv
uv run --locked python -m examples.neowise_blocks docs/benchmarks/variability/neowise.csv --rust
```

This work uses NEOWISE survey products and the NASA/IPAC Infrared
Science Archive. JPL/Caltech operated NEOWISE with NASA funding.
IPAC at Caltech operates IRSA under contract with NASA.

## Labeled populations fixed before timing

1. Keep the first 8, 12, 16, 20 or 22 W1 visits. Divide their error
   vector by its median. Retain the visit times. Discard the observed
   flux. Simulate independent zero-mean Gaussian residuals with those
   errors. This assumes a known zero baseline and calibrated uncertainties.
2. Use NumPy PCG64 seeded separately by (3812026, draw, visit count).
   Assign each curve to a shuffled balanced design. A quarter contain
   noise alone. Equal fractions have a one-visit brightening, a three-visit
   bright plateau or a two-visit dimming. Each signal has constant absolute
   amplitude 2, 3, 4, 6 or 10 times the window's median uncertainty.
   Pick a uniform start with an untouched visit on either side. These
   are injections at observed times, without a model for events missed
   between visits.
3. Pass the same three float64 arrays to `bayesian_blocks` with
   `fitness="measures"` and `ncp_prior=1.32+0.577*log10(n)`. Only the
   import changes. Fit every object including the quiet ones.
4. Flag a proper subinterval returned by the fitter if its
   inverse-variance weighted mean is at least four formal standard
   errors from zero in either direction. The [detector](../../../examples/sparse_survey.py)
   has no access to labels. This threshold is a decision rule. Fitting
   and testing on the same data precludes interpreting it as a calibrated
   four-sigma significance.
5. For an injection require at least one flagged block of the correct
   sign with intersection over union ≥ 0.5 in sampled visit indices.
   Credit each object at most once. A quiet false positive is any
   flag in a quiet object. Separately count fits split into multiple
   blocks, without applying the detector. Report 95% Wilson intervals
   for sample proportions, conditional on this simulation design.

## Independent workers and timing

| Tier | Curves per length per round | Matched rounds | Distinct timed curves |
|---|---:|---:|---:|
| smoke | 20 | 4 | 400 |
| medium | 400 | 8 | 16,000 |
| large | 2,000 | 20 | 200,000 |
| super | 4,000 | 100 | 2,000,000 |

The primary tier is **super**. Each tier runs on its own host. Smoke
checks the protocol only. Smaller tiers exercise the same generator
with different batch sizes. Do not combine them into a larger sample.

- [Build](measure.sh) the locked release with uv. Pin to one logical
  CPU, one thread, Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5.
  The [driver](run.py) uses four isolated processes for the run.
  Stock and control never import Rastropy. Rust and repeat import
  the same installed wheel. They record dispatch during timing.
  This includes counter updates in accelerated costs.
- Exclude one full warm-up draw. Each subsequent round has fresh
  simulated inputs and the four processes see identical copies.
  Use a balanced four-round crossover with seed 2752026. Each worker
  occurs once per position and each ordered pair is adjacent once
  per block. All five lengths run in increasing order in each visit.
- [Elapsed and CPU clocks](visit.py) include prior computation,
  Python loops and every fit. The primary clocks also include
  concatenation, boundary indexing, detection and materialization of
  the list of flagged blocks. Sum the five measured lengths within
  each round. Exclude downloads, template construction, simulation,
  verification, label scoring, output disposal and interprocess traffic.
  Process peak RSS includes those setup and validation allocations.
- Check full input state before and after. Check returned class,
  dtype, ownership, shape, strides, endpoints and ordering. Compare
  hashes of all edge counts, edge bytes, detections, classifications
  and inputs across all four processes. Require every accelerated call
  to use the Rust measurement solver. Any unexpected warning, failure,
  fallback, changed output or missing visit invalidates the comparison.
- Retain all rounds, raw totals and repeat clocks. For each clock,
  use the median paired ratio of stock to Rust, and paired savings.
  Bootstrap whole rounds 10,000 times with NumPy `default_rng(3812026)`,
  using linear 2.5 and 97.5 percentiles. Withhold claims unless the
  stock/control and Rust/repeat ratio intervals both fit inside
  [0.95, 1.05]. Faster requires a median above 1.05 and lower limit
  above 1. Slower requires a median below 0.95 and upper limit below
  1. Otherwise report inconclusive. Require the lower limit to reach
  100 for a 100× claim. Apply the same checks to exploratory length
  slices. Intervals describe within-host repeatability only and
  have no multiplicity correction.

## Reproduce

```sh
bash docs/benchmarks/variability/measure.sh /tmp/sparse-check smoke
bash docs/benchmarks/variability/measure.sh /tmp/sparse-survey super
```

Choose fresh output directories. The [hosted workflow](../../../.github/workflows/sparse-survey.yml)
runs medium, large and super. The full comparison executes eight million
timed fits across the four processes and takes substantially longer
than running just one solver. The [ten-project denominator](../../workflow-timings.md)
is unchanged.
