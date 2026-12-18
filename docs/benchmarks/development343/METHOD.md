# Timing iteration over ZTF DR24 positions

How much of a full sky catalog can we save when a program visits
individual positions as Quantities? The workflow starts with the same
[observed ZTF DR24 rows](../development342/METHOD.md) as the previous
study. It reads object IDs, right ascension and declination from local
Parquet, builds a degree Quantity, visits each position, combines the
objects in radians and transforms ICRS positions to Galactic coordinates.

## Inputs and timing boundaries

* The [driver](measure.sh) checks the complete archive SHA-256, then uses
  prefixes of 16,384, 131,072 and 899,259 objects. The last is the entire
  shard. These are nested datasets from one field.
* For stock, repeat, prior and current, time `list(source)` on the freshly
  built two-column Quantity. This includes all yielded array objects
  and the list. Also time preparation from file open through list creation,
  then the call `u.Quantity(measurements, unit=u.rad)` separately.
* The full clock starts before local file open and stops after the
  Galactic transform with all lists and arrays live. It includes one
  scope around iteration and collection in each Rastropy arm. The inner
  clocks exclude scope entry and exit. Download, imports, garbage
  collection before each visit, validation and teardown are outside.
* The array control keeps the numeric columns together and uses
  `source.to(u.rad)`. It has no list clock. This option changes the code
  and is useful when the program has no need for the intermediate objects.
* Record both wall and process CPU time in nanoseconds. Peak RSS is the
  process high-water mark through validation, cumulative across visits.

## Controls and acceptance

Build [prior](https://github.com/BowangLan/rastropy/tree/1211660ae5a9b72c2dfe53b56945ca916f97b6ab)
and the new branch from locked sources in release mode. Use CPython
3.12.16, NumPy 2.5.5, Astropy 7.2.4 and PyArrow 23.0.0. Pin the process
to one logical CPU with one numerical thread on Linux x86-64. Import
both binaries under distinct package names. Stock and repeat have all
scopes closed. Prior already accelerates the constructor.

Use eight hosted jobs, one per slot. Each performs a warmup and a
measured cycle per size, in ascending size order. The [orders](../development342/measure.py)
balance position and adjacent pairs of stock, repeat, prior and current
in each four-slot block. Put the array alternative at the start or end
on alternating hosts. No timing exclusions or retries. Check every
row's unit, dtype, shape, flags, strides, backing array and ordered
value digest after timing. Require matching ordered IDs, positions,
radians, Galactic outputs, warnings and restored class bindings. Audit
dispatch only during warmup, including the exact number of native rows.

Report median times and medians of within-host ratios. Bootstrap
10,000 paired draws of eight hosts with replacement using NumPy
default_rng(3432026), with percentile 95% intervals. Suppress speed
claims if the stock/repeat interval extends outside 0.95–1.05.
Require a median above 1.05 and lower endpoint above 1 for a gain,
or below 0.95 and upper endpoint below 1 for a slowdown. Otherwise
report inconclusive. A 100× result needs a lower endpoint above 100.
The array arm is descriptive. The selected ten-project denominator
stays unchanged.

## Reproduce

From the measured revision with its parent available, use a different
slot from 0 through 7 on each host. ZTF_CATALOG can point at a local
copy of the pinned file.

```sh
bash docs/benchmarks/development343/measure.sh 0 "$(mktemp -d)"
```
