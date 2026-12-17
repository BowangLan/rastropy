# Timing exact decimal Julian dates

## Motivation and scope

[Astropy's time guide](https://docs.astropy.org/en/stable/time/index.html)
describes string subformats for high precision. [The source survey](../development229/SURVEY.md)
finds time operations in public astronomy code. It supplies no frequency
for this particular format. A time column conversion is a separate benchmark
and has no vote in the [ten-project comparison](../../workflow-mix.md).

Input comes from the NANOGrav Collaboration's [15-year timing release,
version 1.0.1](https://doi.org/10.5281/zenodo.8104459), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See
[the data paper](https://arxiv.org/abs/2306.16217). We take the third
field from each observation in all 76 primary narrowband `.nb.tim` files
in archive order. The [extraction](extract.py) retains all printed digits.
It discards headers, comments, other columns and 260 timestamps on
UTC leap days. [PINT](https://nanograv-pint.readthedocs.io/en/latest/_autosummary/pint.pulsar_mjd.html)
uses a different fractional-day convention on those days. This experiment
treats the remaining digits as ordinary UTC MJD for numeric transfer.
It does no clock correction, barycentering, filtering by science flags
or timing analysis.

Use the pinned [derived column](https://github.com/BowangLan/rastropy/tree/573979ccfd47d451c4e2d722a2e37d422617586b).
To rebuild it from the upstream archive, with about 600 MiB of free space,
run the following from the repository root.

```sh
study=docs/benchmarks/development305
curl --fail --location --retry 3 'https://zenodo.org/records/8104459/files/NANOGrav15yr_PulsarTiming_v1.0.1.tar.gz' -o ng15.tar.gz
uv run --locked --no-sync python -BIS "$study/extract.py" ng15.tar.gz mjd.gz
```

The extractor verifies the original SHA-256. The experiment checks the
uncompressed bytes against the digest in [study.py](study.py).

## Cases fixed before publication

Each clock includes construction of a new `Time`, export of Julian dates
as text, and scope entry and exit in the accelerated arm. See the
[unchanged Astropy caller](../../../examples/julian_dates.py). No time
object or result cache survives from a previous visit. Only the file case
includes reading and writing. Download and decompression precede timing.

| Task | Rows | Input and output |
|---|---:|---|
| medium | 8,192 | First rows, bytes |
| large | 131,072 | First rows, bytes |
| full | 829,357 | Whole observed column, bytes |
| super | 4,146,785 | Five copies in one array, synthetic capacity test |
| unicode | 131,072 | Same prefix as large, Unicode both ways |
| file | 829,357 | Whole column, LF-delimited ASCII read and fixed-width JD write including file close |

The file case uses a warm OS page cache, with no fsync. It models local
processing and omits durable storage latency.

## Design and acceptance criteria

Run on Linux from a clean checkout with uv, Rust and a C toolchain.
Use a fresh output directory per invocation. [The public workflow](../../../.github/workflows/julian-text.yml)
builds a locked release wheel and runs each case separately.

```sh
for task in medium large full super unicode file
do
    bash docs/benchmarks/development305/measure.sh "$task" "$(mktemp -d)"
done
```

Pin one CPU per process and restrict common thread pools to one thread.
Run stock Astropy twice under independent labels and the scoped version
once per round. Exclude the first round, which verifies native dispatch.
Time two shuffled blocks of all six permutations with seed 3052026.
Retain all twelve pairs. Record wall and process CPU nanoseconds and process
high-water RSS in KiB, which includes setup and earlier visits in the job.

Require unchanged inputs, matching SHA-256 for both stored parts, printed
text including padding and any output file, identical shape, strides, dtype,
flags, time settings and cache keys, owned arrays, cache hit by identity,
no warnings, restored bindings and unchanged source and binary digests.
Fail on the first discrepancy.

Report median paired stock/current and stock/control wall ratios with
percentile 95% intervals from 10,000 resamples of whole rounds using
NumPy default_rng(3052026). The control interval must lie in [0.95, 1.05]
for a stable result. Require a lower bound of 100 to clear 100×. A gain
requires median above 1.05 and lower bound above 1. A regression requires
median below 1/1.05 and upper bound below 1. Otherwise report inconclusive.
Intervals describe this runner and workload only.
