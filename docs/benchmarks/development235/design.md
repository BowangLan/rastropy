# Fermi LAT timing design

Use the original photon FITS file for mission week 448. Keep file order.
Medium and large include 100,000 and 1,000,000 rows centered at the
first UTC 2017 event, index 2,230,311. Super includes all 3,776,789 events.
Every sample straddles a leap-second boundary. These samples overlap.

At each size compare four operations in order.

1. Add the prepared seconds Quantity to the TT reference epoch from
   Gammapy. This includes TimeDelta creation and compensated arithmetic.
2. Request UTC on prepared TT events with an empty scale cache.
3. Request TAI on prepared UTC events with an empty scale cache.
4. Open the original FITS file, read times and pointing, energy and
   identification fields, calculate TT and UTC, construct a six-column
   Gammapy EventList, and select the two hours around the UTC New Year
   with an inclusive start and exclusive stop. The output stays in memory.

Use an isolated unmodified reference process. In a fresh process with
the installed wheel check dispatch, outputs and warnings against the
reference before timing. Check prepared inputs before and after each
case, Julian components, storage, state, selected columns and IDs, and
the file hash at process entry and exit. Compare every warmup and
timed result to the saved observations. For prepared scale calls,
replicate before timing and verify scale cache reuse after timing.
No network services. Record mistakes and retain every measured trial.

Use Linux CPU 2 and one thread per numerical runtime. The full test
suite can run on CPU 0. Reads may be warm. Compare original Astropy,
identical Astropy control, and the candidate with entry and exit
inside the clock. Collect garbage before each trial. Capture routing
only on warmups. Use one warmup per role per task followed by all six
permutations in order 012, 120, 201, 210, 102, 021.

Report ratios of wall-time medians and 95% percentile intervals by
resampling six paired rounds 10,000 times with NumPy default_rng
seed 235. Include process CPU and cumulative high-water RSS.
The exploratory rule requires a point A/A in [0.95, 1.05], an effect
larger than both 5% and twice the control deviation, and a speed
interval excluding one. The strict timing screen requires the full
control interval within those bounds and a speed lower bound of at
least 100×. This focused study contributes no complete project vote.
