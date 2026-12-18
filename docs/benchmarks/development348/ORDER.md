# Additional integer byte order control

A local scaling probe during the [main study](METHOD.md) suggested that
Astropy's scalar searches on a FITS integer column cost more as the
index grows. This separately specified follow-up checks that hypothesis
before interpreting those results. Keep both studies and their raw
measurements separate.

Use the same three inputs. Prepare independent packed structured arrays
from each input. Keep all eight fields in the same order with the same
75-byte record stride and the same values. For the two matched 2,048-ID
batches, only the byte order of row_id changes. Verify the dtype on the
sorted index itself. Take target numbers floor(i × N / 2048) for
0 ≤ i < 2048 in the full redshift-ordered list of N quasar IDs.
Also measure all targets on a native integer array. That case supplies
an alternative in-memory baseline on the same full query as the main
FITS study. The two studies use different hosts and are not paired.

Use [four fresh hosts](../../../.github/workflows/sdss-loc-order.yml)
with a separate single-core process for each size. Use a fresh Table
and index before each visit. Only time `table.loc[ids]` including
scope costs. The control excludes preparation, conversion, indexing,
I/O, checks and explicit garbage collection. Use the same four arms,
one audit round and eight balanced rounds as the main study. Randomize
the order of the three cases within a round with Python random.Random
seed 348202613 plus ten times the job slot plus the zero-based tier.
Use the same order of arms for each case within a round.

Check every selected column against the bytes at the independent
reference positions. Require matching index values, row labels,
column types, input hashes, non-aliasing, restored bindings and no
warnings. Check owner counts for every accelerated visit and require
dispatch during the unscored round.

Report the median paired ratios of Astropy to Direct and List to
Direct as in the main study. For each matched sample also compare
the two byte orders within the same round for Astropy and for Direct.
Use 10,000 bootstrap samples of whole rounds within fixed hosts with
NumPy default_rng(348202612) and shape (10000, 4, 8). Apply the same
95% intervals and repeat and gain thresholds as the main protocol.
If either stock repeat interval fails, withhold the comparison between
byte orders. These results cover the selection method alone.
