# Can an updated eclipse prediction still find a dip in 2024–25?

This is a follow-up to the [original search](../keller_sample/METHOD.md)
and the [finer-grid study](../bls_resolution/METHOD.md). We know the
previous discovery results and labels. At the original spacing there
were five first-peak matches in Keller Table 1. None of the 33 original
predictions passed the stringent fixed-window test on observations
from 2020–23. The later folded points on J1637+4917 showed a group of
faint measurements outside its predicted window. This suggests a
different question. Once a search provides a candidate, does adding
several years of data to a **local** fit help predict another season?

We specified the following design after that inspection, before
running either local search or assessing 2024–25 magnitudes. We have
counted the available detections in that window and inspected their
dates, program and filter coverage. The original extraction programs
read the raw files in full. This is a retrospective, exploratory test
on known objects. It is neither an independent discovery sample nor
a reproduction of an analysis in the paper.

## Keep all targets and the original clock

Use the same [33 positions](../keller_sample/targets.csv) and the
[original 33 IRSA responses](../keller_sample/provenance.json).
Verify the digests and the two published extracts before creating
the third. Apply the [same selection](../bls_resolution/later.py)
with the 2024–25 date window substituted. Require unique observation
IDs and times within each series and no overlap across extracts.

| Stage | Input | Detections before any further declines |
|---|---|---:|
| Discovery | [Original program and date cuts](../keller_sample/METHOD.md) | 20,879 |
| Update | [58849 ≤ MJD < 60310](../bls_resolution/README.md#test-a-prediction-in-later-observations) | 36,017 |
| Evaluation | 60310 ≤ MJD < 61041, public records available in the frozen responses | 9,656 |

The last group has 62–644 detections per star before validation.
Data stop before the upper date bound. All three stages use HJD
minus the first discovery HJD. Align each filter's median to the
r median within the data used for that fit. Align evaluation data
independently of both fit samples. Use equal weights for BLS and
negate magnitudes. No treatment of proper motion, nondetections,
correlated noise, exposure integration or orbital evolution is added.
See [archival limitations and data credits](../keller_sample/METHOD.md#data-credit).

## Three forecasts per system

Use the grid, available durations and first-peak convention from the
[earlier study](../keller_sample/REPORT.md), based on
[Keller et al. (2022), section 3.1](https://arxiv.org/pdf/2105.14028#page=3).
Never take a harmonic or use a labeled period to center a fit.
Apply neither brightness nor final cuts to the sample. Retain their
status for interpretation. No new Astropy method is needed.

1. **Original.** Keep the first maximum from the entire discovery
   search across both bands. Use its period, center and duration
   unchanged.
2. **Refined.** Use just discovery observations. Add frequencies
   within one cycle of accumulated phase either side of that peak
   over the discovery span. This control isolates a finer local grid.
3. **Updated.** Repeat the identical local search using the union of
   discovery and update detections. Recompute the band medians on
   that union. Keep the same frequency range, spacing and durations
   as the refined control. This comparison varies the data available
   to the fit.

If the discovery winner has frequency index `k`, original step `d`,
baseline `T` days, and band limits `[a,b]` days, its frequency is
`1/b + k d`, where `d = 0.0005 / (b T)`. Use the finely spaced indices
`j = 64 k + h`, with integer `−H ≤ h ≤ H` and `H = 64 b / 0.0005`
(1,280 or 12,800). This is ±1/T. Intersect with
`0 ≤ j ≤ floor(64 ((b/a − 1) / 0.0005 × T))` using the original
operation order. Evaluate reciprocal periods at `1/b + j (d/64)`
with the same upper frequency cap. Check that the original period is
present bit for bit. Keep the winning band fixed. The repeated search
uses at most 25,601 trials per system. There is no second global
search, promotion of a tie, adjustment of the window or free phase
shift using the evaluation data.

Both new fits call `BoxLeastSquares.power` with fast likelihood,
oversampling ten and the original duration choices. Use the first
maximum in increasing frequency order. Keep the mask, tied indices,
winning duration, center, power, depth, post cuts and exposure IDs.
An incorrect discovery peak can remain incorrect.

## How to judge a prediction

Only use the 2024–25 observations for the following assessment.
For each fixed prediction and its strict window, compare the aligned
magnitude of every in-window point to every outside point of that star.
Count +1 when the inside point is fainter, −1 when brighter and zero
for equality. Divide by the number of pairs. This contrast is between
−1 and 1. An equivalent calculation sums doubled midranks minus `N+1`
over the inside points and divides by `m(N−m)`. Within-window pairs
cancel in that sum. The implementation must agree with explicit
pair counting, including ties.

Require five detections inside and five outside and a duration strictly
between zero and the period. Score an ineligible prediction as zero
in the all-star average and report its reason. A zero assigned for
insufficient coverage represents absence of usable evidence. It is
not a measurement of equal brightness.

* **Primary.** Subtract the refined contrast from the updated contrast
  per star and take the unweighted mean over all 33. Give the number
  of positive, equal and negative differences and their full list.
  Include the mean on just the common eligible set as a diagnostic.
  Retain both positive and negative contrasts.
* **Secondary.** Compare both local forecasts to the original on this
  same evaluation set. Report coverage, the number of 15 fixed
  in-range Table 1 matches at one original step, and the 2024–25
  [rotation diagnostic](../bls_resolution/METHOD.md#outcomes) on all
  99 predictions with the same threshold `1/1980`. Give all counts
  without choosing a new cutoff. A label match need not predict
  the correct phase. An apparent dimming need not identify the
  orbital period.

No population inference or causal claim follows from these 33 stars.
The contrast can also change with cadence, duration or the mix of
filters. A missing or unsupported forecast must remain visible.
Record any departure from this plan.

## Paired benchmark

Measure producing the 66 local results from the same discovery seeds
and two local photometry files. Include reading the files, validation,
magnitude alignment, local grids, model creation, calls, scopes,
masks, selection and writing a CSV. No evaluation data, labels, global
discovery, downloads or extra verification enter these times. Peak
resident memory includes checks. Separate CPU and elapsed clocks
measured in nanoseconds. Use one logical CPU, Astropy 7.2.4, NumPy
2.5.5, CPython 3.12.16 and the [published Linux x86-64 wheel](../../wheels.md).

Each fresh stock process must never import Rastropy. Use
`accelerate_transit_search(workers=1)` around the same calls in the
candidate process. Check original bindings before and after, no
warnings, unchanged inputs and models, dispatch, every defined
periodogram field, shape, dtype, layout, aliasing, maxima, masks,
exposure IDs and output file identity. Record any [no-fit trials](../eclipse_selection/completion/README.md)
and corresponding complete-call delegations. Retain failed journals.
Do not silently drop a target or a visit.

Run an untimed rehearsal on a subset, one complete warmup round,
then two balanced four-round blocks with Astropy, its repeat, Rastropy
and its repeat. Use a shuffled four-treatment Williams square in each
block with NumPy `default_rng(3952026)`. Require every placement and
directed neighboring pair once in each block. Report medians of the
eight matched ratios. Resample matched rounds together with replacement
10,000 times using an independent generator with the same seed and
linear 2.5 and 97.5 percentiles. Require both primary-to-repeat ratio
intervals within [0.95, 1.05] for each clock. Otherwise withhold that
speed claim. Require a median above 1.05 and lower endpoint above one
for a gain. CPU time is primary. Do not fold the earlier global searches
into this estimate. These repetitions characterize this one machine
and sample.
