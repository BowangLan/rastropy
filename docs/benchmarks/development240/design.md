# Epoch and Fermi pipeline design

Use [Fermi week 448](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
with the first 100,000, first million and all 3,776,789 photons.
Preserve original order. The smaller inputs overlap the larger ones.

* **FITS offsets** adds a contiguous big-endian seconds Quantity to
  the scalar TT reference returned by Gammapy.
* **Native offsets** performs the same call with native byte order.
  Preparation, FITS access and hashing are outside both addition timers.
* **Pipeline** repeats the [previous file workflow](../development239/design.md)
  from reading FITS through 1–100 GeV selection, including run splitting,
  table construction and Gammapy stacking. Both accelerated roles
  enter and exit the time and stacking scopes inside the timer.

Run an unmodified stock worker with no Rastropy import first.
Check the full event results against the previous stock catalog.
Compare each prepared output's two part hashes with the stored
parts in the corresponding full event stack. Require unchanged
inputs, layout, metadata and warning observations. Check every return
against the fresh oracle. Collect garbage between calls. Keep process
startup, downloads and correctness checks outside the timers.

Use separate persistent workers for the previous and current wheels.
Each runs a stock role and a candidate role. Pin both to CPU 2 with
one numerical thread. Wait for one result before requesting the next.
First compare both candidates and both controls once on each input
in a separate correctness pass. Start fresh processes for timing
after build and project tests finish. Give each role one dispatch-checked
warmup per case and run twelve balanced rounds. The four orderings
0132, 1203, 2310 and 3021 form a balanced block, repeated three times.
Roles 0 and 1 use the previous wheel's process, 2 and 3 the new one.
Even numbers are stock. Rotate the start of the block by case index.
This balances slots and ordered neighbors within each block.

Report ratios of medians and percentile 95% intervals using 10,000
resamples of entire rounds, seed 240. Compare each wheel with its own
stock control. Also report previous over current and the two stock
roles against each other. Treat a direction as exploratory only when
the stock ratio differs from one by at most 5%, the candidate ratio
differs by more than both 5% and twice the stock deviation, and its
interval excludes one. A timing screen further requires a lower bound
of 100× relative to stock and the entire control interval within 5%
of one. This single analysis cannot add a complete project vote.
Report all valid trials, including regressions. No automatic retries.
