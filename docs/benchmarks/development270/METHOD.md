# Lunar illumination on survey timestamps

We measure a local file read through the final fraction returned by
[Astroplan 0.10.1](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/astroplan/moon.py).
Its calculation calls Astropy's Sun and Moon ephemerides, measures their
angular separation and uses both distances to calculate the lunar phase.
The [worker](../../../benchmarks/lunar.py) uses Astroplan's public
`moon_illumination` with the built-in ephemeris.

## Selection and limits

Use the recorded MJD column in row order from
[this NEOWISE year-one partition](https://nasa-irsa-wise.s3.us-west-2.amazonaws.com/wise/neowiser/catalogs/p1bs_psd/healpix_k5/year1/neowiser-healpix_k5-year1.parquet/healpix_k0=0/healpix_k5=0/part0.snappy.parquet).
The [IRSA FAQ](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/faq.html)
describes the times as approximate. We use them as supplied in UTC
without correcting the midpoint. This computes geocentric metadata
at real detection times. A spacecraft line of sight would require its
own position. This task is separate from Astroplan's selected scheduling
tutorial. The nested cuts and individual detections have no independent
votes in the [ten-project assessment](../../workflow-mix.md).

| Tier | First rows | Different MJDs |
|---|---:|---:|
| Medium | 8,192 | 32 |
| Large | 65,536 | 101 |
| Super | 732,246 | 309 |

## Comparisons

* Stock and control are independent processes with the original imports.
* Scope uses the original Astroplan imports. It enters
  `accelerate_observing` and `accelerate_time_scales`.
* Local enters the time scope and substitutes the two Rastropy imports
  for `get_body` and `get_sun` in Astroplan's Moon module during the
  calculation. It retains the original Time class. The substitutions
  are confined to the benchmark process and included in the time.
* Unique uses NumPy's `unique` on the raw input MJDs, calls the stock
  routine on that shorter clock and expands the fraction with inverse
  indices. This is a separate algorithmic control. Its storage and clock
  state differ. It must match every illumination byte for this input.

For each tier fix ten rounds of five fresh processes, one process at a
time on a single logical CPU with numerical thread counts set to one.
Use the cyclic rotations of the arm indices 0, 1, 4, 2, 3 and their
reversals, shuffled with seed 20261216 plus the zero-based tier index.
Each arm occupies each slot twice and follows every other arm twice
within rounds. Launching in segments is allowed. Revalidate the earlier
records from the same revision and runtime before appending any worker.
A failed worker leaves a pending record and stops the series.

Each process first runs 512 rows to initialize imports and tables.
Wall time includes all scopes, dispatch counting, local Parquet reading
from a warm file cache, UTC Time construction, solar and lunar positions,
phase geometry and the final fraction. Exclude interpreter and dependency
startup, the warmup, pre-call collection, final observation hashes and
network. Report CPU time separately. Linux process peak resident memory
is sampled immediately after the timed call and includes initialization.
All arms start with the same consumer lock. Only the two candidates
import Rastropy.

Require the same input hash, fractional illumination array type, dtype,
layout, flags, byte hash, range, clock type and metadata, scale cache
keys and Julian date words, no warnings, restored bindings and the
expected native dispatch. Compare within a tier. Only the Unique arm
has the reduced requirements above. Checks assume SHA-256 collision
resistance. They do not imply unobserved state or all-input equivalence.

Divide stock median time by each candidate's median. Use 10,000 paired
bootstrap draws of whole rounds with seed 20261216, NumPy default_rng
and percentile endpoints 2.5 and 97.5. Require the stock/control interval
inside [0.95, 1.05]. A gain also requires the entire candidate interval
above one and a point improvement over one exceeding both 5% and twice
the absolute stock/control deviation from one. Require a lower endpoint
of at least 100 and a passing stock screen for a 100× result. Incomplete
tiers have no timing verdict. No outlier removal. Report all arms.

## Reproduce with uv

Use Linux x86-64, Python 3.12, Rust, a C compiler and a clean checkout.
The [runner](run.sh) checks the input digest, builds the release wheel
and creates a fresh locked consumer. Allow several GB for the build
and environments, at least 2 GiB available RAM and several hours for
all 150 processes. Use one tier for a shorter experiment.

```sh
s=docs/benchmarks/development270
bash "$s/run.sh" medium
bash "$s/run.sh" large super
```

Set `CPU` to an allowed core and `WISE_FILE` to an existing partition
to avoid downloading the same data again. The underlying module accepts
`--stop K` to end after worker K of the selected tier. Continuing with
a higher K in the same output directory rechecks all earlier records.

This research makes use of NEOWISE data products from the Jet Propulsion
Laboratory and California Institute of Technology, funded by NASA, and
the NASA/IPAC Infrared Science Archive.
