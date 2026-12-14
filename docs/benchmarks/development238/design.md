# Stacking Fermi photon runs

Use the first 100,000, the first 1,000,000 and all 3,776,789 rows of
the [week 448 file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits).
Split in input order on changes of RUN_ID. Use the original classes,
methods and previously imported aliases throughout. The observations
in smaller cases also occur in the larger cases.

* Numeric uses Astropy `vstack` on energy, direction, run and event IDs.
* Time uses `vstack` on TT timestamps derived from elapsed mission
  seconds and the FITS reference epoch.
* Events uses Gammapy's `EventList.from_stack` on the six columns.
* Pipeline opens local FITS, builds the six columns and event lists,
  stacks with Gammapy and selects energies in [1, 100) GeV. Include
  all of this in elapsed time. Exclude imports and network transfer.

The first three cases start with prepared, reusable inputs. Timed
calls have warm input metadata and time caches. All cases run on
logical CPU 2 with one numerical thread. Other project tests and
builds may run on separate cores. Timing uses a warm filesystem.
The candidate includes scope setup and teardown on each call.
Stock Astropy and a second Astropy control run without the scope.

Compare a stock process that never imports Rastropy to a separate
candidate process before starting the measured worker. Validate
all columns and both parts of every epoch, selected rows, labels and
layout, table properties, input snapshots, post-call caches and input
data, warnings, captured Gammapy logs and independent result storage.
Check dispatch on warmups only. Collect garbage before each call.
Keep checks and input and output hashes outside the timed region.

Use one warmup per role, then all six orders 012, 120, 201, 210, 102,
021 with 0 for stock, 1 for control, 2 for candidate. Report ratios of
wall-time medians. Sample the six rounds as whole units with replacement
10,000 times using NumPy seed 238 for 95% percentile intervals. An
exploratory direction needs a ratio interval excluding one, a control
ratio within 5% of one and a change exceeding both 5% and twice the
control deviation. A speed screen additionally requires a lower bound
of 100× and the full control interval within [0.95, 1.05]. Retain
regressions and inconclusive cases. Process CPU medians and cumulative
peak RSS are separate diagnostics. This stacks observed events and
tests one downstream selection. It adds no complete project votes.
