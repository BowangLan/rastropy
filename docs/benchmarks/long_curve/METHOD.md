# How much work does a million-observation fit save on one CPU?

The [initial comparison](../gaussian_pruning/README.md#does-the-same-solver-work-on-one-million-observations)
found the same four edges in Rust and in Astropy. That single Astropy
run finished in about five hours. We also inspected and replayed the
100,000-point pilot and both results on three public wheels. Those
observations motivate this new experiment. None contributes a timing
sample. Both inputs and the answers are known in advance. This is a
repeatability study of one pipeline on one machine.

## Inputs and outputs

Use the exact [seeded curves](../gaussian_pruning/million.py) and
the default Gaussian point-measurement fitness at `p0 = 0.05`.
No preliminary segmentation, decimation, precision reduction or
restriction to the vicinity of a change is allowed. A single fit
consumes the entire time, value and uncertainty arrays. These
simulations include irregular sampling and measurement noise but
omit telescope effects and stellar variability other than one
180-observation decrease.

Require both new implementations and every new Astropy run to reproduce
the full [pilot](../gaussian_pruning/pilot.json) and
[million-point](../gaussian_pruning/million.json) observations at
their respective sizes, including ordered boundary indices, binary64
edge bytes, values, ownership, dtype, strides and flags. Check the
same input array fingerprints before and after. Require all original
bindings on exit, one accepted Gaussian fit per accelerated call,
no fallback, no warnings, matching package identities, a new
interpreter for each visit and no Rastropy import in stock processes.
Fail on any discrepancy. Keep partial journals and disclose incomplete
comparisons. Do not selectively rerun visits.

## Comparisons and clocks

Use the [public wheel](../../wheels.md) on Linux x86-64, CPython
3.12.16, NumPy 2.5.5 and Astropy 7.2.4. Pin all visits sequentially
to one logical CPU on the same development machine. Restrict library
thread counts to one. Record processor, runtime, native binary digest,
wheel digest, module hashes, source, UTC start and end, process
affinity and peak resident memory. Other activity on the machine
can still contend for caches, memory bandwidth and CPU time.

Each matched round contains these three calls.

1. **Astropy** uses the unmodified `astropy.stats.bayesian_blocks`.
2. **Direct** uses `rastropy.stats.bayesian_blocks`.
3. **Scoped** uses the same pre-imported Astropy callable as the first,
   inside `rastropy.accelerate_bayesian_blocks()`. Include creating,
   entering and leaving the scope.

Time both the fit alone and the full [observation procedure](../gaussian_pruning/million.py),
including data generation, array hashing, boundary extraction and output
checks. Record CPU and elapsed nanoseconds. The primary comparison
uses process CPU time for the full procedure. Capturing the native
dispatch is enabled during each accelerated fit. Exclude imports,
interpreter startup, package inspection, a 600-sample warmup check
against stock in each worker, and journal I/O. Peak RSS includes
all of the worker. The driver includes no GPU work.

Use `A` for Astropy, `D` for direct and `S` for scoped. The execution
order below balances the position of each implementation separately
at each size. Each larger round is preceded by two smaller ones.
Use all nine rounds. The million-point rounds balance position,
but cannot balance every directed pair.

| Group | 100,000 samples | 100,000 samples | 1,000,000 samples |
|---|---|---|---|
| 1 | ADS | SDA | DSA |
| 2 | SAD | DAS | ADS |
| 3 | DSA | ASD | SAD |

## What counts as a speedup?

For each implementation and size show every time, median and range.
Compute the median of the matched Astropy-to-candidate ratios. Show
a conservative observed range using fastest Astropy over slowest
candidate through slowest Astropy over fastest candidate. It includes
every possible pairing of the recorded times. Three or six rounds
cannot establish a reliable population confidence interval.

For each clock, size and stage, require the ratio of maximum to
minimum time to be at most 1.05 within **each** implementation being
compared. Withhold the speedup if either fails. Otherwise require
a lower endpoint above 1.05 for a gain and at least 100 to claim
100× here. Report the raw data even for unstable comparisons.
These are deliberately narrow checks on particular inputs. They
cannot establish equivalent worst-case complexity, physical
detection sensitivity or speed across users.
