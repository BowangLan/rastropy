# Independent Kepler timing on a hosted CPU

The [local run](bins.json) used a shared development machine. Both
stock-repeat intervals extended outside the stability limits, so neither
local speedup qualifies. A separate ZTF validation ran on another
logical CPU during the final part of the second local case.

Run the same [protocol](BINNING.md) once on a dedicated GitHub-hosted
runner. Keep the input files, build options, environment, timing code,
cases, all 12 rounds, order, seed and decision criteria unchanged.
Check the [two-column results](kepler.json) against the hosted
interpreter and compare all timed outputs to local stock. Retain both
experiments and interpret each with its own control. Do not pool trials
or rerun based on speed. The [workflow](../../../.github/workflows/kepler-scatter.yml)
records the hosted results.
