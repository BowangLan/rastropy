# A faster search for changes on quiet light curves?

The [population study](../populations/README.md) found that the
reverse Rust scan could rule out over 98% of candidate intervals in
rapidly changing Gaussian data. The same implementation visited all
125,025,000 possible intervals on ten quiet simulations. Does bounding
the possible means improve that case without changing the scientific
answers or slowing down the cases that already work well?

This plan fixes the comparisons before the hosted runs. Development
already used the earlier observations and simulations, including the
amount of pruning and an exploratory check of a forward solver. The
two 50,000-point cases use fresh pseudorandom data. A local check of
the two outputs and a trial of the Kepler driver preceded the hosted
measurement. They contribute no timing samples. The one-million-point
correctness exercise below has a separate seed.

## Inputs and work

* Repeat the [same eight Gaussian workloads](../populations/METHOD.md)
  with their original preparation, detector and file writer. These
  include the four 2011 Kepler light curves (KIC 8692861, 9726699,
  9832227 and 9650712), Davenport et al.'s short-cadence GJ 1243
  series, and three sets of ten 5,000-point simulations. Use the
  [same source hashes and download locations](../populations/archive.py).
  Compare against the earlier archived observations as well as the
  current unmodified Astropy reference. The long and short cadence
  data for GJ 1243 do not represent independent stars.
* Add two [50,000-point simulations](long.py). For each use NumPy
  `default_rng(3872026)`, intervals in minutes from a geometric
  distribution with probability 0.90, independent reported standard
  deviations uniform on [0.65, 1.55) and normal measurement errors
  at those scales. Use the same draws twice. Subtract 0.9 from
  samples 23,500 through 23,679 inclusive in the second curve.
  The units are arbitrary. These are quiet and one-dip controls,
  with no correlated noise or instrumental systematics. Neither
  one represents a specific telescope.
* Fit the full Gaussian Bayesian Blocks recurrence at `p0=0.05`.
  Keep every output boundary. Compare the internal edge indices
  with both injected boundaries and report extra edges. Do not
  tune the penalty, crop a window or round a boundary to a label.
  A displacement is an absolute distance in sample indices. Supply
  both indices so a reader can apply their own tolerance.
* For the 50,000-point curves start before generation and end after
  writing all intervals to ECSV. For the original eight cases use
  the [same worker](../populations/visit.py) as before. Include
  reading or generating the input, preparation, fitting and saving
  ECSV, including detection on GJ 1243. Measure the fitting stage
  inside that interval. Exclude network, imports, explicit garbage
  collection, untimed preflight, correctness checks and output
  deletion. Count resident memory across the entire worker.

## Arms and checks

Use Linux x86-64, one logical CPU, Python 3.12.16, NumPy 2.5.5,
Astropy 7.2.4 and SciPy 1.18.1. Build release wheels for the
[reverse implementation](https://github.com/BowangLan/rastropy/tree/42fe87920c882906e79be1a7551668c23a8d4e97)
and the code under test with identical build and lock files,
separate target directories and the same compiler. Require the only
implementation changes between them to be the Gaussian solver and
its new submodule. Workers alternate on the same logical CPU and
remain alive throughout a case. The time to load a process and the
extension is outside the clocks.

Start two independent interpreters for each of unmodified Astropy,
the reverse implementation and the adaptive solver. Only the two
Rust implementations import Rastropy. Call `astropy.stats.bayesian_blocks`
or `rastropy.stats.bayesian_blocks` with the same inputs. Check all
calls and reject unexpected fallback, warnings, input mutation,
binding or version changes, differences in array shape, ownership,
layout, dtype, boundaries, saved bytes, detection lists or scores.
Record file and array digests, host, stack, source, wheel and
extension identities. Preserve raw visits in execution order.

For each workload run one warmup round followed by two blocks of
six rounds. Shuffle the six workers and the order of the six rows
with `random.Random(3872026)`. In each block require every worker
to occur once in each position and each ordered neighboring pair
once. Within each position do eight complete visits per single
long-cadence Kepler file, three per 5,000-point simulation set,
and one per GJ 1243 short-cadence or 50,000-point case. Divide the
sum of a position's clocks by its visit count. These are batches to
reduce jitter. They do not increase the independent round count.

Report the median seconds and maximum sampled resident memory.
Use CPU as the primary clock and elapsed time as a separate check.
Report the median of the twelve paired ratios for Astropy over
adaptive, reverse over adaptive and Astropy over reverse. Resample
whole rounds with replacement 10,000 times via `default_rng(3872026)`
and the linear 2.5 and 97.5 percentiles. Check each implementation
against its repeat. For each comparison require both relevant
control intervals inside [0.95, 1.05]. Otherwise withhold the claim.
A gain requires a median ratio above 1.05 and lower bound above
one. A slowdown requires a median below 0.95 and upper bound below
one. Require a lower bound of 100 for a 100× claim. Keep every
round. No reruns to improve a control. Intervals describe repeatability
on the measured machine and inputs.

## Separate scaling and correctness checks

Use [this unmodified Astropy program](million.py) for a 100,000-point
pilot and a 1,000,000-point challenge on one simulated curve each.
Generate separate draws with seed 3862026 and the same distribution
as above. The first dim point is at 47% of the sample count, and
the duration is 180 observations. These checks started locally during
development. The pilot was inspected before launching the larger
check. A single local run per input amid other development activity
does not support a speed ratio. Compare the complete observation,
including actual selected edges and file-independent fingerprints.
Do not infer population sensitivity from a single recovered dip.

The [rounding argument](PROOF.md) gives conditional guarantees.
The reference comparisons validate particular inputs empirically.
The measurements cannot establish performance on arbitrary data,
a speed distribution across users, or the reliability of a physical
classification.
