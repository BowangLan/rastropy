# What would faster time-series analysis let us measure?

The first question is whether a search can include more sources without
missing signals or increasing false positives. Track elapsed time,
peak memory, agreement with Astropy and recovery against independent
labels on the same inputs. [Four measured examples](science/README.md)
show how different speedups can save similar amounts of time.

## 1. Search for eclipses at the published frequency spacing

[Keller et al. (2022), section 3.1](https://arxiv.org/abs/2105.14028) had
232,956 white dwarf candidates with at least 100 measurements. Variability,
skewness and faint-epoch cuts reduced that number to 16,916 before
running Astropy’s [box least squares search](https://docs.astropy.org/en/stable/timeseries/bls.html).
The authors report approximately one week on 32 cores. Their selection
also controlled false positives. There is no evidence that removing
all cuts would produce a useful sample.

| Experiment | Periods per source | What it establishes |
|---|---:|---|
| [64 ZTF candidates](benchmarks/development355/METHOD.md) | 512 over 1–40 days | Repeatable time for this small grid on prepared data |
| [Two injected eclipses](benchmarks/eclipse_grid/REPORT.md) | 1,095,001 and 6,570,001 | Both strong signals recovered, 3.37× and 7.02× faster |
| [ZTF J1637+4917](benchmarks/eclipse_grid/README.md) | 6,535,967 over 0.01–0.1 days | 172.13 s to 19.90 s on one CPU. Exact agreement with Astropy, first maximum outside the one-step tolerance |

The two equal maxima for J1637 select the same 15 observations. The
published period lies closer to the second one. Keep the first-maximum
score as defined and report ties separately. This distinction matters
when a search agrees perfectly with Astropy but misses an external label.
The [initial full-grid experiment](benchmarks/keller-bls/README.md)
includes the grid construction and both masks. The repeated measurements
above supersede its single overlapping timing passes.

In the [33-binary study](benchmarks/keller_sample/README.md), the
same one-hour CPU budget reached eight stars with Astropy and 33
with Rastropy. Both implementations matched the same five first
peaks given time to finish. The longer observing window for J1637
gave a direct match. J1724+6044 would have been lost to our initial
variance cut despite a matching period. Six other binaries were
missing from the original input catalog. Relaxing filters later in
the pipeline would still have missed them. These are known systems.
Keep target selection, photometric quality, false alarms and the
cost of follow-up in the comparison before estimating survey yield.

The [newer three-way comparison](benchmarks/bls_screen/README.md)
repeated all 428,950,215 periods per pass on fresh hosts. Astropy
needed 197.86 CPU minutes, the earlier Rust code 30.31 and the new
code 19.81. At a fixed 20 minutes, both primary and repeat passes
finished 3, 21 and 33 stars respectively. All implementations gave
the same five matches after the full search. Dividing times from
different host groups would confound hardware and implementation.

The [frequency precision study](benchmarks/bls_precision/README.md)
tested one potential difference between CPU and GPU searches. Storing
only the frequency array in 32 bits changed **six** winning eclipse
masks while preserving all five published period matches. Keep the
observation IDs when comparing methods. For J1513+7037 one exposure
replaced another with no change in the count.

The [selection experiment](benchmarks/eclipse_selection/README.md)
sampled 64 Gaia DR2 candidates before testing variability. Searching
all stars recovered 9 shallow injections compared with 5 after the
initial cuts. Those 47 additional searches used 36.12 CPU minutes with
Rastropy. Gains at the two larger depths were two and one recoveries.
Every recovery involved at least ten exposures touching the simulated
eclipse. The one lead in unaltered observations failed the later
phase test. One shuffle per source produced no leads. These small
controls cannot estimate survey yield. A CPU/GPU comparison still
needs equivalent grids, a stated precision and transfer costs.

On the original observations, the [CSV search](benchmarks/eclipse_budget/README.md)
took 407.47 CPU minutes with Astropy and 31.38 with Rastropy on
all 64 stars. Astropy spent 41.39 minutes on the seven stars that
passed the initial cuts. The 95% interval for the difference between
that budget and the full Rust search includes zero. Count the trial
periods for the intended stars before budgeting follow-up work.

The [scoring comparison](benchmarks/bls_objective/README.md) found
one additional published period, J1513+7037, when maximizing depth
signal-to-noise (SNR). The initial variability screen would have
discarded this star. With that screen and the post-search cuts,
both scores kept four matches. Changing the implementation alone
preserved every SNR answer and reduced the 33-star search from
355.55 to 19.04 CPU minutes.

At [64 Gaia positions](benchmarks/bls_objective/FIELD.md), SNR
recovered 32 injected eclipses and likelihood 21. SNR also passed
44 of 64 shuffled light curves. The variability screen cut that to
four and kept 29 recoveries. A score or cut that rejects the shuffled
cases without losing the shallow eclipses would save the most review.

Using [each measurement's quoted error](benchmarks/weighted_bls/README.md)
reduced first-peak matches from five to one with likelihood and six
to three with depth SNR. All four settings agreed across libraries.
For four of the five affected stars, the winning box exceeded half a
cycle for at least one score. [Applying the limit during fitting](benchmarks/half_orbit/README.md)
raised accepted weighted likelihood matches from one to three among
15 known systems. Review work rose from eight to 15 candidates.
J2219+5628 and J1724+6044 matched, though the earlier variability
screen would still have rejected J1724+6044. Neither passed the
later phase test. The [Python example](../examples/short_eclipse_search.py)
uses the same grouped Astropy calls with both implementations. The
[field comparison](benchmarks/half_orbit/METHOD.md#paired-outcomes)
tests the extra review burden on unchanged and shuffled light curves.

On the [complete grids for the same systems](benchmarks/bls_complete/README.md),
AVX-512 saved about two CPU minutes for weighted likelihood and
1.7 minutes for weighted depth SNR compared with AVX2. Only those
two settings met the rule for a dispatch check. All 528 visits
matched the archived Astropy answers. Keep the reported errors
and score fixed when comparing processors.

In 62 of 64 unmodified Gaia light curves the highest likelihood
favored a box longer than half a cycle. With SNR that fell to 10 of
64, but 44 candidates passed the cuts instead of one.

A [Rust trial](../rust/src/bls/unit/dense.rs) sums the phase bins and
fills the screening arrays in one pass. On 33 ZTF curves with 2,048
sampled periods each, all 264 outputs matched the current kernel.
Taking the fastest of eight visits for each case, the median gain was
1.11×. The host was shared and had no AVX-512, so this is a reason to
measure further, not a result. The build flag `rastropy_bls_dense_trial`
turns it on, and released wheels leave it off. Enable it only after
complete searches match Astropy and beat the current kernel on both
AVX2 and AVX-512 hosts.

The [fourfold search](benchmarks/bls_resolution/README.md) fit the
original budget with **135.54 CPU minutes left**. First-peak matches
fell from five to three of 15 at a fixed tolerance. Counting any
equally strong peak gave nine on both grids. Two losses involved
unchanged eclipse masks. No prediction passed the later phase test
on 36,017 observations from 2020–23. The dates and fitted widths
made success impossible for 67 of 99 windows. Check the treatment
of equal maxima and the power of the follow-up test before spending
more time on finer grids.

The [local fits](benchmarks/eclipse_update/README.md)
hold the frequency grid fixed and vary the amount of photometry
available to the fit. On the 9,656 detections reserved for evaluation,
the updated fits raised average contrast by 0.285. The original,
refined and updated forecasts each matched five published periods.
None passed the rotation test. An [additional timing check](benchmarks/PHASE.md)
showed that even ideal brightness measurements could pass for only
three of those 99 windows. Evaluate what a test can detect with the
available dates before interpreting a negative result.

For [four fixed predictions per star](benchmarks/score_forecast/README.md),
combining 45,673 later measurements allowed only 32 of 132 predictions
to pass even in principle. None passed. Examine sensitivity to the
observing cadence and the choice of test before drawing conclusions
about follow-up efficiency. Preserve the distinction between a
published period match and later dimming at the fitted phase.

For [seven double white dwarfs](benchmarks/double_wd/README.md), four
more years of observations raised direct period matches from one to
three. The other four fits landed on half the published period.
Extending the upper limit from 0.1 to 0.2 days changed no answer and
added 133 CPU minutes with Astropy or 5.7 with Rastropy. Next, test
whether folding each candidate at twice its period separates the two
eclipses. Use new targets for that test, since these results suggested it.

Costs for different amounts of work are compared in minutes.
Speedup ratios compare the same work.

## 2. Test variability detection across populations

The [ten-workload comparison](benchmarks/populations/README.md)
now covers a catalog of 6,107 flares, a lower-scatter star, an
eclipsing binary, a galaxy, photon arrivals, infrared visits and
controlled signals. Both solvers wrote identical outputs. Among the
Gaussian simulations, work ranged from 1.06% to 100% of candidate
intervals. Changing the detector altered the flare list. Changing
the solver preserved it.

The [new Gaussian comparison](benchmarks/gaussian_pruning/README.md)
tracks which block means can still win. On 50,000 simulated quiet
samples, it reduced the previous Rust time from 2.04 s to 13.52 ms.
On the observed lower-scatter quarter of Kepler-69, the gain over
the previous Rust version was 1.14× for the whole job. All three
implementations still placed the end of a simulated dip eight
samples late. Compare the recovery of weak changes across more
cadences and noise models before applying a detection threshold.

The [million-observation simulation](benchmarks/gaussian_pruning/README.md#does-the-same-solver-work-on-one-million-observations)
has a known 180-point dimming event. Both solvers put one boundary
one observation late and the other one observation early. The
[timing study](benchmarks/long_curve/README.md) verified the boundaries
in all 27 fits across two sizes. Generating, fitting and checking one
million points took a median 4 h 32 min of CPU time with Astropy,
911 ms with the direct import and 654 ms in the scope. Repeat timings
varied by more than 5% for each method. We withheld all ratios.

[Bayesian Blocks](https://docs.astropy.org/en/stable/api/astropy.stats.bayesian_blocks.html)
partitions measurements or event times into intervals. The number of
candidate boundaries that [Rust can rule out](benchmarks/development293/PROOF.md)
depends on the data. The [17-quarter Kepler-69 job](benchmarks/development294/README.md)
cannot predict performance on a quiet star. In the
[Flaires survey](https://www.aanda.org/articles/aa/pdf/2025/03/aa51340-24.pdf#page=4),
the authors used visit-level WISE measurements and an explicit prior.
Exposure counts alone do not say how many points reached the fitter.
The [2026 correction](https://www.aanda.org/articles/aa/pdf/2026/08/aa61646e-26.pdf)
addresses inferred radii and luminosities. The visit prior used here
comes from equation 3 of the original paper.

The [short-series implementation](benchmarks/variability/PROOF.md)
accepts Gaussian measurements from two visits onward. Screening
[two million simulated light curves](benchmarks/sparse_dispatch/README.md)
took 1,076.28 s with Astropy and 10.04 s with Rastropy. The same
Rust solver with the earlier Python checks took 15.51 s. All three
returned the [original detections](benchmarks/variability/README.md).
Among 500,000 quiet curves, 34.55% split into several
blocks and 0.307% triggered a flag. A boundary alone gives weak evidence
for an event. Test additional cadences, correlated errors and unknown
baselines before applying these rates to a real survey.

Keep exposure and visit times separate. Include the work that prepares
the observations in end-to-end comparisons.

In the [infrared flare experiment](benchmarks/infrared_survey/README.md)
both solvers located **225 of 823** catalog peaks within 90 days.
Shuffling the same observations gave a median of 10 matches across
100 draws. Most matches came from the 397 hosts with at least 16 visits.
The 80.48× fitting gain became **4.42×** from opening a local FITS file
to closing the candidate CSV. The fastest solver now spends most of
the job reading and preparing visits. Keep the exposure selection and
the [magnitude conversion](benchmarks/infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)
fixed when comparing the numerical results.

The [field comparison](benchmarks/infrared_controls/README.md)
matched 582 hosts to nearby NEWS sources on catalog brightness,
color and error before inspecting the comparison light curves.
Both implementations flagged the same 116 hosts and no neighbors.
Only 278 neighbors had enough usable visits to fit. Requiring both
members to have two visits left 276 pairs and 96 flagged hosts.
Actual variability in the field is unknown.

The search recovered 4 of 241 two-visit injections at four times
the median error and 141 at eight times. The
[coverage analysis](benchmarks/infrared_controls/REPORT.md#how-many-sources-had-enough-data)
shows why counting detections alone can be misleading.

The [calendar experiment](benchmarks/infrared_cadence/README.md)
kept all 582 field sources, including 270 with no usable visits.
A 50% brightening lasting one year was recovered on 17.34% of
possible start dates and 84.64% of eligible dates. At 180 days
the corresponding rates were 0.71% and 86.26%. The number of
visits explains part of the apparent gap between groups with
different reported errors. Typical visit counts differ by nine.
Changing the solver reduced 95,490 fits from 86.48 CPU seconds
to 733 milliseconds. Generating the signals and selecting the
bright runs now account for most of the remaining 6.12 seconds.

A [separate single-visit list](benchmarks/infrared_alerts/README.md)
recovered 9.57% of simulated 90-day starts and brought recovery for
180 days from 0.71% to 18.38%. It added 16 alerts among 582 known
hosts and none among 582 nearby sources. Brightening W1 alone also
triggered alerts on one source where W2 was already high.

The [57,154 fits](benchmarks/infrared_alerts/TIMING.md) took 47.79
CPU seconds with Astropy and 416 ms with Rastropy. The full
single-visit experiment went from 50.66 to 3.28 CPU seconds.
Selection and counting then consumed 85.9% of the remaining time.
In a [paired follow-up](benchmarks/wise_batch/README.md), batching
that review with the same Rust solver saved 1.97 CPU seconds. Both
review programs agreed on 312,679 block boundaries and all decisions.
The next bottleneck depends on the task. Reviewing candidates now takes
846 ms of the 1.36 s simulated experiment. Preparing the observations
takes 235 ms of the 292 ms FITS-to-CSV job. Keep both costs separate
from the time saved by switching solvers.

[Dividing each visit's exposures](benchmarks/wise_split/README.md)
recovered only five of the 16 extra alerts in both alternating halves.
Four repeated in all 32 random splits. Some targets remained bright
on both sides but lost to another peak. Check sensitivity to flare
shape and to ranking.

The [past-only replay](benchmarks/wise_history/README.md) recomputed
each baseline before the next visit. All 17,978 Bayesian Blocks
fits matched Astropy, cutting the replay from 13.96 CPU seconds to
0.984 seconds. The scientific gain from choosing a low-flux state
instead of a single historical mean was smaller. For a 90-day,
50% brightening on the field sources, first-visit recovery rose by
0.0233 percentage points over all possible start dates. On catalog
hosts the first alert matched five more dates, with 922 extra alerts.
Keep both the sensitivity and the review cost in a follow-up plan.

The [four-way timing study](benchmarks/wise_prefixes/README.md)
separated the fitting library from the review code. With batched
review, the same import change took the full replay from 9.113 to
0.364 CPU seconds (25.43×). With Rastropy fixed, batching the
review cut its part of the job from 492 ms to 200 ms. All four
programs wrote identical decisions. Neither study includes the
cost of loading and grouping the original exposures.

The [reporting comparison](benchmarks/wise_notice/README.md) saved
829 of 1,180 reviews at a cost of 63 of 203 host date matches.
In the field sample a single source accounted for all changes to
first-visit recovery. Evaluate recurrence on a larger independent
field sample before applying the same rule to a live alert stream.

For each population, report all of the following.

- Number of objects, observation counts, cadence, gaps, uncertainty
  model, quality cuts, fitness and prior.
- Wall time, CPU time, peak resident memory and the number of fits that
  ran in Rust, delegated to Astropy or failed.
- Exact boundary agreement, including ties and low-count inputs.
- Signal recovery, false positives and uncertainty where labels exist.
  Clearly mark synthetic signals and unlabeled data.

## 3. Make acceleration observable

[Profile an existing script](profile.md) to find expensive Astropy
calls and compare a candidate using verified outputs. On the
33-binary ZTF sample, two of 84 star and filter pairs have only
one observation. The [example](../examples/ztf_blocks.py) reports
82 Rust fits and those two fallbacks. An inactive scope has its own
[diagnostic](scripts.md#why-did-astropy-handle-this-call).

A researcher should be able to install a pinned build, try the
[direct function](../README.md#try-bayesian-blocks), run a
[script with the original imports](scripts.md), and see which calls
reached Rust. Unsupported environments and scientific inputs need
specific explanations. A successful import alone does not establish
that a native kernel ran. Keep the reference path and the ability to
disable acceleration for an independent check.

The [WISE platform check](benchmarks/wise_platform/README.md)
traced differences in candidate scores to the magnitude conversion.
Sharing the input fluxes made the output files identical across all
three systems. The [portable example](../examples/wise_visits.py)
saves and verifies the visit data for a second fit. Keep the actual
measurements when comparing published scores near a threshold.

The [installation check](profile.md#verify-the-installed-build) now
compares both time-series scopes with the local Astropy and verifies
that two deliberately small calls return to Astropy. It reports
the native binary fingerprint for comparison with a script profile.
Correct answers alone cannot identify which implementation ran.

The [offline comparison](benchmarks/demo_local/README.md) is included
in [both previews](wheels.md). It uses the same 897 ZTF measurements
with the local Astropy and Rastropy. All [18 wheel checks](benchmarks/demo_local/v2/README.md)
matched on 33 Bayesian Blocks boundaries, the eight arrays from
`BoxLeastSquares.power` and the 11 observations inside the eclipse.
The CPU measurements supported a speedup in eight and twelve checks,
respectively. The other repeat timings varied too much to claim a ratio.
This example searches around a known period. Use the
[full-grid results](benchmarks/bls_screen/README.md) for recovery.

The [earlier preview records](benchmarks/doctor_check/README.md)
link the native fingerprints to the two downloadable packages.
On Linux x86-64 each package installed from a single uv lock across
CPython 3.11, 3.12 and 3.13. A [public download check](benchmarks/doctor_check/DOWNLOADS.md)
compared both editions on Linux x86-64, Linux ARM64 and Apple Silicon.
All 18 installations matched their local Astropy. The six Python 3.12
installations also agreed on the winning weighted depth SNR period
for 897 observations of J1637+4917. It missed the published period
by 4.19 frequency steps. Six arrays varied between x86 and ARM.
The [phase check](benchmarks/doctor_check/PHASE.md) found 449
other trials where that changed a mask. The two best masks survived.
Even one identical wheel gave different WISE scores on two machines.
Retain the photometry, runtime and platform with every result.

The [Astropy 8.0.3 compatibility study](benchmarks/astropy8_replay/README.md)
compared both methods with the installed reference on all nine
Python and CPU combinations. The [public preview](wheels.md#use-astropy-803)
uses Astropy for unrelated operations. The two implementations
wrote the same infrared predictions on each host. Results varied
between machines even with the reference package. In the
[paired timing study](benchmarks/astropy8_cost/README.md) the
earlier `7e4200f` preview ran the whole infrared search 3.87× to 5.05×
faster by CPU time. The J1637 eclipse search improved 13.34× on
Linux x86-64 and 1.09× on Linux ARM64. Apple eclipse repeats failed
the stability check.

On the [same grid in a separate comparison](benchmarks/arm_bls/README.md),
the ARM64 window filter cut Linux CPU time from 202.76 seconds with
Astropy and 186.50 with the earlier preview to 50.15 seconds. Both
maxima and the same 15 observations survived on Linux and macOS.
Median process memory on Linux rose from 520 to 582 MiB relative to
Astropy. The Apple M1 repeats for the new build still varied too much
for a speedup claim. These results cover one unweighted likelihood
search. The proof and the measured grid address different questions.
The [proof](benchmarks/arm_bls/PROOF.md) bounds the error when rejecting
windows, while the [comparison](benchmarks/arm_bls/REPORT.md) checks
the complete returned arrays on each host.

## How the original goal is tracked

The original engineering target remains **100× for 90% of workflows**.
One of the [ten project examples](workflow-timings.md) met the timing
criterion. Two are adapted or partial and cannot qualify. Neither this
sample nor the [source survey](benchmarks/development368/README.md)
establishes a population frequency. Keep the denominator fixed and
report negative results. New method names or several timings from the
same workflow cannot turn one success into several.

For prioritization, first compare against a reasonable Astropy
implementation. Reading a JWST header once [reduced a 128.2× advantage
to 2.59×](../README.md#how-fast-is-reading-fits-keywords).
Even an infinitely fast implementation of a stage that accounts for
95% of a job leaves 5% of the original time and caps the whole-job gain
at 20×. Concentrate on end-to-end savings, scientific agreement and
recovery before adding more APIs.
