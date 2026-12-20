# Compare an existing Astropy script

If you do not yet know which scope to use,
[profile one run](profile.md) or try `rastropy profile --compare` on a
repeatable script. That command adds one untimed launch to the comparison
and checks its outputs against the original script.

Use `python -m rastropy.benchmark` to measure the time you wait at the
terminal, including Python startup, imports, entering and leaving the scopes
and closing files. It runs the same script in three new processes per round.
Your code keeps its original Astropy imports.

**Use a trusted, deterministic script that is safe to run repeatedly.**
Each process gets an empty temporary working directory and closed input.
Use absolute paths for input files and relative names for new outputs.
The runner removes the temporary results after checking them. The working
directory is not a sandbox. Network calls, database writes, changes to the
script directory and writes to absolute paths still have their usual effects.
Avoid interactive input, external side effects, clocks in output files,
unseeded randomness and background processes.

## Try it with the SDSS catalog

From a checkout with Rust and uv, put a copy of the
[SDSS DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits)
in the current directory or change the input path. The example analyzes
7,441 spectra and writes one ECSV table per process.

```sh
uv run --locked --python 3.12 python -m rastropy.benchmark \
  --scope jackknife --out benchmark-results/my-estimates \
  examples/sdss_jackknife.py "$PWD/Superset_DR12Q.fits" estimates.ecsv --tier medium
```

Open `benchmark-results/my-estimates/compare.html` in a browser or share
`comparison.svg` from that directory. The JSON file holds the raw clocks,
fingerprints, version information and warmup dispatch counts. Choose a new
output directory for another run. The runner refuses to overwrite an existing
one. The example can take several minutes, depending on the machine.

For a smaller quick check, run the [map script](../examples/sdss_redshift_maps.py)
on the same catalog. The output argument `maps` is relative and the script
creates the directory each time.

```sh
uv run --locked --python 3.12 python -m rastropy.benchmark \
  --scope fits-header-copies --scope fits-header-edits \
  --rounds 6 --out benchmark-results/my-maps \
  examples/sdss_redshift_maps.py "$PWD/Superset_DR12Q.fits" maps
```

## Results with a fresh Python process

The [hosted comparison](benchmarks/development358/README.md) runs the
two examples above with 24 paired rounds on one CPU per case. It includes
launch, imports and shutdown. A shorter bar means less time.

<picture>
  <source media="(max-width: 640px)" srcset="benchmarks/development358/scripts-mobile.svg">
  <img src="benchmarks/development358/scripts.svg" alt="Time from Python launch to exit. Astropy and Rastropy, respectively. 20 sky maps 0.253 s vs 0.242 s, 1.04×. Jackknife · 1 bin 1.138 s vs 0.607 s, 1.87×. Jackknife · 8 bins 8.528 s vs 0.766 s, 11.14×. Jackknife · 199 bins 24.043 s vs 1.093 s, 21.94×.">
</picture>

All 300 launches produced the expected file and stream digests. The
20-map result was below the threshold for a clear gain. For the
283,225-spectrum analysis, the median time dropped by almost 23 seconds.
[See the controls and intervals](benchmarks/development358/REPORT.md).

## Use your own script

1. Check that your program runs in an empty working directory. It must write
   a nonempty regular file there or print a deterministic result to stdout.
2. Choose relevant [scopes](scripts.md). List them before the filename.
   Everything after the filename goes to your script, including flags.
3. Pick a new report directory. Allow enough temporary space for one run.
   The default 12 rounds start 39 processes including three warmups.
   Choose a multiple of six between 6 and 120 with `--rounds`. Larger
   samples help characterize machine variation.
4. Check the native call table, both stock times and the confidence intervals.
   Keep unsuccessful or inconclusive results when reporting benchmarks.

The default timeout is 600 seconds for each script process. Set
`--timeout 1800` for half an hour per run. The watchdog targets the direct
child only. Set `--threads N` to change the five numeric thread limits
from their default of one. These settings affect OpenBLAS, MKL, OpenMP,
NumExpr and Rayon. The runner inherits CPU affinity, sets a fixed Python
hash seed, disables bytecode writes and defaults Matplotlib to Agg.
Pin the whole command with `taskset` on Linux for a one-CPU benchmark.

## What is verified?

The unscored stock run supplies the reference. Every process must exit
successfully and match the SHA-256 of stdout and stderr, and the fingerprint
of the output tree. That includes relative names, empty directories, file
sizes and every file's SHA-256. Symlinks and special files are rejected.
Mismatches, timeouts and unsuccessful exits stop the comparison. Nothing
is published for an incomplete run.

The runner checks the script and standalone absolute file arguments before
and after all visits. That check omits directories, files reached indirectly,
arguments of the form `--key=/path` and changes reverted within the run.
No path rewriting occurs. It does not compare metadata such as permissions
or file modification times, intermediate in-memory state, calls to external
services or results outside the working directory. Byte equality cannot
establish correctness of an algorithm or equivalence on unseen inputs.

Only the accelerated warmup uses `--audit-file`. The audit is separate from
the script's stderr. It is evidence of warmup dispatch. Scored processes
run without instrumentation. A scope can transparently delegate some inputs
to Astropy. A missing Rust record withholds a performance claim.

The report includes the script basename, scope names, dispatch details and
digests of the file arguments and argument list. Review reports before
publishing them. Script arguments, stream contents and output files are
not copied into the report. Child errors can appear in terminal diagnostics.

## How to read the chart

Each block of six rounds visits every ordering of the two stock processes
and one scoped process once. The chart shows median wall times. The paired
speedup uses the median of stock time divided by Rastropy time within
each round. Resample whole rounds 10,000 times with seed 20261220 to get
a percentile 95% interval. The interval describes variation across rounds
on one host. It does not model different computers or other workflows.

The entire stock versus stock-repeat interval must fit inside 0.95–1.05.
A gain requires a paired median above 1.05 and a lower bound above 1.
A loss requires a median below 1/1.05 and an upper bound below 1. Other
stable comparisons report no clear change. A slow launch or file read
can dominate an otherwise fast numerical method.

## Check a saved report

```sh
uv run --locked --python 3.12 python -m rastropy.benchmark \
  --check benchmark-results/my-estimates
```

This recomputes the schedule, paired estimates and chart bytes from
`report.json` without executing the script again. Use the same Rastropy
and NumPy versions that generated the report. This checks internal
consistency, without authenticating the author or the original clocks.
