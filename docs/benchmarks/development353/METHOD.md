# Automatic legend placement in the Kepler-69 notebook

[Workflow](../../../.github/workflows/kepler-plots.yml) · [Driver](driver.py) ·
[Child](replay.py) · [Original measurement protocol](../development339/METHOD.md)

## Full workflow

Use the [original Lightkurve transit search](../development215/notebook/exoplanets-identifying-transiting-planet-signals.ipynb)
and the same offline search table and 17 Kepler FITS products as
[the previous comparison](../development339/REPORT.md). Reuse its
observer, 17 unmodified cells, nine plotted outputs, locked interpreter
and Matplotlib 3.11.2. Time a fresh interpreter through shutdown.
This includes imports, hash checks, entering and leaving the scopes,
input, both transit searches, plotting and observation overhead.
Download and the parent comparisons are outside the interval.

The primary clock is wall time for the entire process. Two secondary
clocks are the sum of the five scatter cells (19, 25, 29, 36 and 39)
and the sum of the transit search cells (15 and 32). Use cell 25 as a
separate diagnostic of masking and plotting the in-transit samples.
All three diagnostics are nested. Only the full job carries project
weight. These are elapsed times on one logical CPU.

## Comparisons

Use a single runner with one process per visit, one worker for transit
searches and one numerical thread. Use four configurations with the
[same schedule](../development275/schedule.py) as before. Stock and
control run Lightkurve with original Astropy and Matplotlib. Both
accelerated processes use the same release wheel with transit searches,
clipping, binning, unit parsing, FITS reading and card access enabled.
Current alone adds `accelerate_plot_legends()`. This is a downstream
Matplotlib optimization. Astropy and Lightkurve still build and
transform the scientific data.

Perform an unscored warmup in stock, control, previous and current order.
Record dispatch then, including a positive count of Rust point tests
and packed scatter offsets in current. Require the prior FITS and unit
routes on both configurations. Require restoration on every run, the
same archived observations in all arms and no network requests in
the notebook. Run two randomized blocks of four balanced rounds.
Every configuration occurs twice in each position and every ordered
pair of distinct configurations occurs twice within rounds. Keep all
measurements. Reject any scientific mismatch.

## Estimation

For each clock report median elapsed seconds by configuration, then
medians of stock/control, stock/current and previous/current within
rounds. Resample the eight rounds with replacement using NumPy
default_rng(2782026) and the 2.5 and 97.5 percentiles of 10,000
resampled medians. Withhold both speed claims if the stock repeat
interval extends outside 0.95 to 1.05. Require a median above 1.05
and a lower limit above one for a gain. Require a median below 0.95
and an upper limit below one for a loss. A 100× project vote requires
a stable full workflow and a lower limit at least 100.
