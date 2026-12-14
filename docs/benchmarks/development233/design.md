# Survey target export experiment

Retain every sample. Verify the unchanged inputs, complete independent
Astropy outputs and scoped and local calls before starting the experiment.
The three input cases are the first ZTF row group, all SDSS DR12Q
superset rows and all ZTF objects. Use one fresh single-thread process
per comparison on CPU 0, 1 and 2 respectively. Processes on different
CPUs can overlap each other and verification. Every call starts from
a catalog file and overwrites a local text file containing one target
per line. Include opening and closing the files, preparing coordinates,
any selection, scoped dispatch, sexagesimal formatting and serialization.
Use the default NumPy floating policy and default warning action.
Check returned lists, frame cache presence, column bits, output digests,
first and last entries and warnings outside the measured interval.

The field comparison uses a one-degree disk at (17°, −28°) and at
least ten measurements on ZTF, requiring zero catflags in the full
shard case. For SDSS select CLASS_PERSON 3 and Z_VI above 3. Apply
one full warmup per role and all six balanced permutations of Astropy,
an identical Astropy control and the scoped candidate. Require the
A/A point ratio within 5% of one, a change larger than both 5% and
twice the A/A deviation and a paired interval excluding one to
describe an exploratory change. Separately report whether the A/A
interval lies completely within [0.95,1.05] and the speed interval
lower bound reaches 100. The cases supply no project votes.

For the entire unfiltered input use a 1,024-row warmup on the same
source. Collect four Astropy and scoped pairs in alternating order.
Then collect four more alternating pairs of an explicit two-column
Astropy alternative and the scoped candidate. The alternative formats
each column as an array and combines strings in Python. Record its
warnings separately because this changes callback granularity. All
three paths must match the complete saved file, type and coordinate
values. These expensive unfiltered comparisons lack the identical-call
control and are descriptive, regardless of point estimates.

Compute ratios of median times with paired percentile intervals
from 10,000 resamples of rounds with replacement, seed 233, also
recording process CPU and cumulative peak RSS. Keep all control data.
Do not replace interrupted attempts silently or retry automatically.
