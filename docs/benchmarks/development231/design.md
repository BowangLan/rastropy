# Measurement plan

Use the pinned original ZTF DR24 data and complete default ECSV bytes
from study 230. Verify every source array hash and ECSV byte digest.
For 131,072 then 524,288 then 2,475,295 visits measure the original
Astropy Table reading a file with format ascii.ecsv, then separately
overwriting and immediately reading a file with the same format.
Warm one 8,192-row cycle per role and preflight the candidate with
the full data and dispatch checks. Compare both scientific and hidden
values to the stored inputs with zero substituted only under the
default empty-field mask. Preflight and check post-call stream bytes,
source, metadata, class, and trace outside the timed span.

Use all six orders of Astropy, identical second Astropy and scoped
Rastropy. Three rounds per fixed CPU, two workers, staggered to limit
coincident peaks. Use single-thread numerical libraries. No outlier
deletion, replacement or retries. Retain process CPU time and peak
RSS in addition to elapsed time. Use the study 230 ratio of medians
and 10,000 paired bootstrap samples within worker, seed 231.
Require an A/A median within 5% and an effect larger than 5% and twice
the control deviation, with a 95% interval excluding one, to call an
exploratory gain. For a 100× timing result require the entire 95% A/A
interval inside [0.95, 1.05] and a lower speed bound of at least 100.
Retain other ECSV engines as separately named controls. These data
do not represent any of the ten downstream projects in full.
