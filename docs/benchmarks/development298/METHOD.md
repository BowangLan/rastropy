# Ordered vector densities and shared quadrature nodes

## Question and comparison

Does batching the Gaussian evaluations and sharing grid powers speed up
the same cosmology programs while preserving their recorded values and
random state? Use the [original four tasks, five positions, downloads,
clocks and scoring rules](../development297/METHOD.md), with **one
change of comparator**. Replace the six-scope arm in that schedule
with the single-worker ensemble scope from
[the prior release](https://github.com/BowangLan/rastropy/commit/a13bf974ec0cd4f4bd0a30e4d419d7f9255328ae).
All three accelerated configurations run the same Python wrapper.

* Stock and control run the original packages in two independent processes.
* Previous runs the earlier scalar Rust ensemble scope on one CPU.
* Serial runs the new ensemble scope on that same CPU. The CPU can
  evaluate several independent queries per instruction.
* Parallel runs the new scope using the first two to four logical CPUs.
  Only this configuration may use multiple CPUs.

Record the selected density width (1, 4 or 8) after the timed
measurement. One denotes the scalar implementation. The
[implementation](../../../rust/src/lens_ensemble.rs) also uses scalar
reductions for worker chunks of fewer than three queries. The
width is a process capability and does not measure vector utilization.
A scalar choice is a reportable outcome. Keep the task and the timing.

## Data and boundaries

The original [lenstronomy notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
uses a simulation of three lenses, 10,000 samples each, 100 walkers,
100 burn-in steps and 100 production steps. Start the clock before
scope entry and stop after rendering and exit. The inner time is the
sampling cell. Pin the original extraction, packages and seed. Only
the complete single-CPU result against stock can qualify for the
existing lenstronomy project vote.

The [other scans](../../../examples/lens_ensemble.py) each fit an
unweighted density to the full [public distance chain](https://github.com/shsuyu/H0LiCOW-public/tree/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains)
for J1206 (67,570 rows), RXJ1131 (500,000 rows) or PG 1115 (3,626,960
rows). Score 32 cosmologies per system at fixed matter fraction 0.3.
The full measurement includes scope setup, file parsing, fitting,
evaluation and scope exit. The inner time starts after parsing.
The study measures software performance and parity. These scans do
not reproduce the [collaboration's analysis](https://arxiv.org/abs/1907.04869).

## Controls and acceptance

Build separate locked release wheels with the same toolchain,
one from a Git archive and one from the current checkout.
Use the [same measurement function](../development297/worker.py)
for both builds and the two independent stock arms.
Each task uses a separate hosted Linux runner. Restrict BLAS to one
thread, set CPU affinity and start a fresh interpreter for each visit.
Exclude interpreter startup, data downloads, wheel builds, input hashes,
initial imports, output hashing and writing the records. Report the
peak RSS of the process, including setup, and measured process CPU time.

Require identical outputs and terminal RNG state with no warnings
within each task. Begin with an unscored audit of all five configurations.
Require the same trace of every accepted parameter pair passing the
parameter bounds, all grid points, lens predictions and density scores,
and every completed move including acceptance masks and both RNG states.
Require 401 accelerated calls in the notebook and one in each scan
during the audit. The gate measurements include tracing. Timed visits
disable that tracing and check observations and restored bindings again.
Preserve incomplete records if an audit fails. No automatic retry or
exclusion of inconvenient results.

Keep ten measured rounds in the [original balanced order](../development297/study.py)
(seed 2972026). Use median paired wall-time ratios and 95% percentile
bootstrap intervals, pairing entire rounds for all comparisons
(10,000 draws with the same seed). For each clock require the entire
stock/control interval in [0.95, 1.05]. An unstable control makes
all comparisons at that boundary inconclusive. Require median above
1.05 and low endpoint above 1 for a gain, median below 1/1.05 and high
endpoint below 1 for a regression, low endpoint at least 100 for the
target. These intervals describe within-job variation under exchangeable
rounds. Different runners do not represent repeated measurements on one
machine.
