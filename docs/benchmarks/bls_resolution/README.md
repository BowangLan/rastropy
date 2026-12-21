# Can more trial frequencies improve an eclipse search?

The [original comparison](../bls_screen/README.md) put the same
428,950,215 trial periods through all three builds and found five
first-peak period matches. This follow-up spends part of the saved
CPU time on twice and four times that frequency density. Keep every
original period. Do not use the reference period to limit the search.

[Study plan](METHOD.md) · [Example](../../../examples/ztf_resolution.py)
· [Checks against a single Astropy call](../../../tests/test_bls_resolution.py)

## Estimate the job size

In a [uv checkout](../../../README.md#install-with-uv), the planning
command counts the trial periods without allocating the result arrays.

```sh
input=docs/benchmarks/keller_sample/epochs.csv
uv run --locked --no-sync python -m examples.ztf_resolution "$input" J1637+4917 --density 4 --plan
```

For the 897 measurements of J1637+4917 this gives 7,280,041 short
and 43,680,245 long periods. Use `--rust` instead of `--plan` for
the complete search, or omit both for Astropy. Even one source can
take many minutes and over a gigabyte of memory. Use `--density 1`
for the original grid or `--density 2` for intermediate resolution.

The code uses up to four calls per band. Each evaluates every fourth
frequency on the finest grid. Only one subset needs to be in memory
at a time. A tie between calls must select the earliest frequency
in the original ordering. `frequency_index` is the winning position
on the requested grid, starting at zero in the winning band.

## Repeat the experiment

The [driver](run.py) uses the published Linux x86-64 wheel, CPython
3.12.16 and one logical CPU. Each of eleven partitions contains three
systems. A practice run uses an artificial time span and cannot
supply a scientific result. Use a clean checkout at the measurement
revision, and new directories for each partition.

```sh
out=$(mktemp -d)
bash docs/benchmarks/bls_resolution/measure.sh "$out/test" practice
bash docs/benchmarks/bls_resolution/measure.sh "$out/part0" 0
```

Repeat with partitions 1 through 10 to cover every star. The
[plan](METHOD.md) distinguishes period recovery, independent later
photometry and the time left after buying the extra trials. All
three need a complete set of checked measurements.
