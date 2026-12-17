# Predictions for a sample of strong lenses

## Timed operations

Run the [three-lens cosmography notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
with the [same extraction](../development264/lensing/replay.py), inputs and
[software environment](../development275/consumer/pyproject.toml) as the
[density study](../development289/METHOD.md). Use the installed dependencies
and Agg display. Keep seed 41, three lenses, 10,000 draws per simulated
distance, 100 walkers, 100 burn-in steps, 100 production steps, 100
interpolation intervals and the final figure. The primary clock covers
simulation, sampling and plotting up to the canvas draw and scope exit.
Record a second clock for the sampling cell alone. Interpreter startup,
imports for setup, download and validation stay outside both.

Run a [grid scan](../../../examples/lens_predictions.py) separately on
each of the [published distance chains](https://github.com/shsuyu/H0LiCOW-public/tree/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains).
Use the [same source papers, redshifts and raw inputs](../development289/METHOD.md#real-two-distance-data)
as before. Use all 67,570 J1206 rows, all 500,000 RXJ1131 rows and all
3,626,960 PG 1115 rows. The full clock includes parsing the local
file, constructing a hierArc DdtDdKDE likelihood and evaluating it
at 32 evenly spaced Hubble constants between 64 and 80 km/s/Mpc.
Each evaluation builds a new Astropy FlatLambdaCDM model with matter
fraction 0.3 and a lenstronomy grid with 100 intervals up to redshift
3. The output is a binary64 array of H0 and log likelihood. Exclude
saving the array. The nested clock starts after parsing. These tests
use different systems and measure software behavior on actual samples.
The simplified unweighted scans cannot reproduce the collaboration's
[cosmological inference](https://arxiv.org/abs/1907.04869). They carry
no project votes.

## Comparisons

Use two stock arms, the existing five scopes (flat models, Hubble scales,
lensing grid, angular distances and lens KDE), and those five with
`accelerate_lens_predictions()`. Include scope entry and exit in the
primary time. Use one pinned CPU and single-threaded numerical libraries,
a release wheel and fresh Python processes. Each workload has its own
runner. The files are warm after the hash checks. Record wall and CPU
times in nanoseconds and cumulative process peak RSS, including setup
and checks, in KiB. Compare only within one job.

Before scoring, run one audit round of four processes. Check the complete
sequence of binary64 time-delay distances, deflector distances and
luminosity corrections entering the hyperparameter likelihood. Also
compare the inputs and outputs at the density evaluation, and for the
notebook compare all 17,939 grids. Check dispatch counts and restoration
of the methods. All rounds must agree on the selected outputs and
warnings. For the notebook include the mock data, posterior samples,
log probabilities, final random state, percentiles, plotted pixels and
labels. For each scan compare both sample arrays and all 32 predictions.
Missing measurements or a mismatch stop the job.

Follow the audit with eight timed rounds in two balanced blocks from
[the fixed scheduler](../development275/schedule.py). Use medians of
ratios paired by round and percentile 95% bootstrap intervals with
10,000 resamples of whole rounds and seed 2802026. Use wall time for
decisions. A stock/control interval outside [0.95, 1.05] makes the
comparison inconclusive. With a stable control, a gain needs a median
above 1.05 and a lower endpoint above 1. A loss needs a median below
1/1.05 and an upper endpoint below 1. Require a lower endpoint of 100
or higher for a 100× claim on the complete operation. Nested clocks
have independent controls. Intervals assume exchangeable rounds and
exclude between-host uncertainty.
