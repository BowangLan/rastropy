# Sampling time-delay lenses with independent proposals

## Question and fixed scope

Does batching the independent cosmology proposals in
[emcee](https://arxiv.org/abs/1202.3665) accelerate the complete
[three-lens notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)?
Use the same [extraction](../development264/lensing/replay.py),
[pinned dependencies](../development275/consumer/uv.lock), seed 41,
simulation, 10,000 distance draws per lens, 100 walkers, 100 burn-in
and 100 production steps, 100 grid intervals, and final corner plot
as the [six-scope study](../development295/METHOD.md). Use the full
one-CPU notebook timing for the existing project entry. Its engineering
weight stays at 0.1. No other comparison here earns a project vote.

Also evaluate 32 Hubble constants from 64 to 80 km/s/Mpc with
matter fraction 0.3 on each [published H0LiCOW distance chain](https://github.com/shsuyu/H0LiCOW-public/tree/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains).
Use the [earlier file selection and redshifts](../development289/METHOD.md#real-two-distance-data)
and the original 67,570 J1206, 500,000 RXJ1131 and 3,626,960 PG 1115
rows. The [scan](../../../examples/lens_ensemble.py) uses the public
[compute_log_prob](https://emcee.readthedocs.io/en/stable/user/sampler/)
interface with hierArc's ordinary FLCDM likelihood. hierArc sets the
grid ceiling to the source redshift of each system. The earlier
standalone scans used redshift 3. Compare each configuration here
against its own stock run. These unweighted software diagnostics do
not reconstruct the [collaboration's cosmological inference](https://arxiv.org/abs/1907.04869).

## Five configurations

Use stock and a second identical stock control, the previous six
accelerators together, the new ensemble scope with one worker, and that
scope with up to four workers. The first four configurations use the
same single logical CPU. The parallel one uses the first two to four
available logical CPUs including that CPU. Only it can use more than
one CPU. Report the actual CPU sets and process CPU times. Always
limit numerical libraries to one thread. The Rust scope explicitly
builds its own bounded pool. Include its construction in the timing.
No change is made to the original sampler's proposal moves, backend
or number of evaluations.

Each task uses a separate Linux runner, one release wheel and a
fresh Python process per visit. Time the whole notebook from before
scope entry to after drawing the canvas and scope exit. Record the
sampling cell as an inner measurement. For the other tasks include
parsing, sampler construction and evaluation. The inner clock starts
after parsing. Exclude interpreter startup, setup imports, downloads,
file checks, hashing outputs and writing reports. Record peak process
RSS including setup and validation. File data are warm. Runner load
and CPU generation can differ across tasks.

## Acceptance and scoring

Start each task with one unscored five-process audit. Compare the
Hubble constant, matter fraction, every grid knot and distance, the
three predictions for each lens and the actual two density inputs and
returned log likelihood in order. The native audit reconstructs the
unused magnitude from its two luminosity arguments using the original
scalar logarithms. Trace every completed ensemble move, including the
coordinates, log probabilities, acceptance mask, proposal RNG and
global NumPy RNG. Require the expected dispatch, original bindings on
exit and no warnings. An early local instrumentation check assumed an
absent anisotropy factor. The reference supplies `[1]`. The observer
now requires that list and includes the product by one in its trace.

Every visit must reproduce the original scientific observations
including chain bytes, log probabilities, percentiles, rendered pixels,
labels, mock samples and terminal global RNG, or both observed chains,
the output grid and terminal RNG. A mismatch or missing input stops
that task. Keep all measured rounds, including unstable results.

Run ten measured rounds, one configuration per position twice. Use
the [fixed order](study.py) with five cyclic shifts of a Williams
design and their reversals, then shuffle whole rounds with seed
2972026. Each ordered pair of distinct configurations is adjacent
twice. Report median paired wall-time ratios and percentile 95%
intervals from 10,000 bootstrap resamples of whole rounds with
seed 2972026. Require the stock/control interval to lie entirely in
[0.95, 1.05]. Otherwise the corresponding comparison is inconclusive.
A gain requires a median above 1.05 and a lower endpoint above 1.
A loss requires a median below 1/1.05 and an upper endpoint below 1.
The 100× criterion requires a lower endpoint of at least 100.
Apply the control separately to each timing boundary. Intervals
assume exchangeable rounds and describe within-runner variability.
