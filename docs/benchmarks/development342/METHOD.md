# Collecting ZTF positions with an explicit output unit

The original call is `u.Quantity(measurements, unit=u.rad)`. Each input
measurement is one two-element float32 Quantity containing right ascension
and declination in degrees. A common use for this constructor is merging
individually calibrated positions from a loop. The ZTF archive already
stores arrays. We model the cost of going through individual objects
explicitly and include the direct array calculation as a separate control.

## Data and clocks

* Pin the [ZTF DR24 Npix 558 file](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
  by SHA-256. Read the first 16,384, 131,072 and all 899,259 object
  records in archive order. Preserve the original object IDs. These
  are observed data, with nested prefixes of the same catalog.
* Time the complete operation from local Parquet reading through
  construction of degree measurements, collection in radians, ICRS
  SkyCoord construction and the Galactic transform. Time preparation
  and collection separately inside that operation. The collection clock
  includes entering and leaving the scope once. The full clock stops
  with the output and input objects still live. It excludes later
  teardown, verification, downloads and hashing.
* In each visit use a fresh table batch and fresh objects. Check ordered
  ID, degree, radian and Galactic longitude and latitude hashes, precision,
  shape, strides, flags, base type, input isolation, three individual input
  objects, warning category and message, class bindings and scope counters.
  Require identical observed state across arms on each host. Use a separate
  warmup to check dispatch counts. Only warmup enables route recording.
* Keep the interpreter, imports and filesystem cache warm. Collect garbage
  before every visit. Record raw wall and process CPU nanoseconds and
  process peak resident memory through each check. RSS is a cumulative
  process high-water mark and cannot isolate one arm.

## Arms and order

Build the previous release at [8fd4ce2](https://github.com/BowangLan/rastropy/tree/8fd4ce2fba2eae8a90cf8d4f220a3f8385196bdc)
and the candidate from source under the same Rust and Python toolchains.
Import their native libraries and scope modules under distinct package
names. Both modify the same Astropy class only for the timed constructor.
Use CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5, PyArrow 23.0.0 and
the locked uv environment on Linux x86-64. Pin each host to one logical
CPU and cap numerical threads at one.

Eight hosted jobs use the eight orders in [measure.py](measure.py).
Each job runs the three sizes in ascending order with one warmup cycle
and one measured cycle at each size. A and B use original Astropy with
all scopes closed. C enables the previous Quantity scope. D enables the
current scope. Each four-job block balances position and all ordered
adjacent pairs among A through D. The fifth arm, array, goes first on
odd slots and last on even slots. It runs `source.to(u.rad)` on the
degree array, skipping list creation. It is an alternative algorithm
with a different starting representation for the inner timing.

## Analysis

Require all eight jobs with no time-based exclusions or repeat attempts.
Use median wall times and median within-host ratios. For each clock and
tier draw 10,000 bootstrap samples of eight paired hosts with replacement
using NumPy default_rng(3422026). Use percentile 95% intervals. A speed
claim requires the entire stock/repeat interval within 0.95–1.05, a
median ratio above 1.05 and a lower endpoint above 1. A slowdown needs
a ratio below 0.95 and an upper endpoint below 1. Other outcomes are
inconclusive. Withhold a 100× claim unless the lower endpoint clears
100. Treat the array arm as descriptive. These nested calls do not
change the selected ten-project profile or measure user prevalence.

## Replay

From the measured commit with the parent commit available, run once per
host with a different slot from 0 through 7. Set ZTF_CATALOG to an
existing verified archive to reuse a local copy.

```sh
bash docs/benchmarks/development342/measure.sh 0 "$(mktemp -d)"
```
