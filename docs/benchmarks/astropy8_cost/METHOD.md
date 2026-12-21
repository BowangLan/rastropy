# What does a published build save on each platform?

This is a separate timing comparison for the Astropy 8.0.3 preview.
The section comparisons and numerical checks on earlier builds, the
preliminary Linux smoke tests and the scientific results on these
sources are already known. None supplies a timing sample here.

## Two fixed questions

1. **Can I search an observed white dwarf light curve at the published
   frequency spacing?** Use all 837 retained observations and the exact
   6,535,967 trial periods in the [long band for J1637+4917](../eclipse_grid/METHOD.md).
   Include entering and leaving the scope, one original
   `BoxLeastSquares.power` call, the first maximum and its transit
   mask. Exclude model and grid construction, downloads, disk access
   and additional checks. Use the original unrounded binary64 grid,
   13 durations, oversampling of 10 and the likelihood objective.
   Retain both equal maxima and the original one-step scoring rule.
2. **How much time does a faster fit save in a pipeline with file I/O?**
   Use all 317,755 [infrared exposures](../infrared_survey/METHOD.md)
   of 823 known flare hosts. Prepare the FITS file once, outside the
   clocks. Time the [example](../../../examples/infrared_search.py)
   from opening the FITS file through closing its output CSV. Include
   selection, construction of visits, both bands of every eligible
   source, baseline and peak estimates. Time the Blocks calls as a
   second interval inside that job. Use one Bayesian Blocks scope
   around the fits. Each visit reads the same input, writes a new
   output and checks it. The filesystem cache can be warm. No claim
   about disk or network throughput follows.

## Builds and design

Check the actual downloads and installations on Linux x86-64,
Linux ARM64 and macOS on Apple Silicon. Compare only with the
unmodified installed Astropy on the **same** host. Use ordinary
CPython 3.12, NumPy 2.5.5 and Astropy 8.0.3. Use one logical CPU
from the process affinity mask on Linux. On macOS there is no
equivalent binding here. Restrict numerical library pools and the
BLS worker count to one. Record affinity where available, CPU model,
operating system, runtime, module and wheel digests, command settings,
Git revision, measured source hashes, process IDs, start and end,
and peak process RSS. macOS reports bytes and Linux KiB. Normalize
to bytes. Library imports, Python startup, checks and journal I/O are
outside the clocks. Peak RSS includes setup and inputs through the
end of the timed work, before post-run checks.

Use the [balanced schedule](../eclipse_grid/study.py) for each job.
Each matched round has an untouched Astropy call, an independent
Astropy control, a Rastropy scope around the same Astropy call and
an independent repetition of that scope. Launch every visit in a fresh
process. Never import Rastropy in either reference process. Execute a
complete unscored warm-up round then **eight scored rounds**. Each
four-round block balances position and ordered adjacent pairs. If a
visit fails, preserve the prefix of the record. Do not discard outliers
or automatically retry failed visits. Hosts, workflows and builds
are separate comparisons.

Check every visit against the first stock observation on its host.
For BLS require matching ordered inputs, model state, layouts, all
field digests, winning and tied periods, masks and recovery. For
infrared data check the intermediate visit arrays, selected exposures,
all edges, decisions, fitted counts, state and exact CSV bytes. Never
assume the NumPy magnitude conversion gives identical prepared
measurements across processors. Report differing output fingerprints.
Require no warnings, no mutation, restoration of bindings and a native
route for every targeted call. Keep correctness and cost separate.

## Timing and reporting

Record wall and process CPU nanoseconds. Use **CPU time** for the
primary comparison within each job. Also report elapsed time. Treat
the fit-only infrared interval as a secondary measurement. Report
medians, paired differences and ratios with 95% intervals from
10,000 bootstrap samples of whole rounds, NumPy `default_rng(3802026)`
and linear percentiles. Reuse the [decision rule](../record_checks.py)
on each clock and measurement interval.

Require the two ratios between matched controls to have intervals
inside [0.95, 1.05]. Withhold a speedup if a control fails. Require
a median above 1.05 and a lower endpoint above 1 for a gain.
Require a median below 0.95 and an upper endpoint below 1 for a loss.
A 100× claim requires the lower endpoint to reach 100. Show absolute
times even when the ratio is withheld.

The comparison measures two fixed workloads. It does not estimate
scientific yield, characterize all users of a platform, rank CPU
models, establish a difference between Astropy releases or change
the [ten-project denominator](../../workflow-timings.md).
