# Preparing energy bins for larger observation lists

Use the same 2.2 [Gammapy installation](../development292/consumer/uv.lock)
as the [tutorial study](METHOD.md). Run statements 0 through 62 from the
[public source](../development292/inputs.json) to prepare spectra 23523,
23526, 23559 and 23592. Build fresh named copies in order before each
visit. The 4, 16 and 64 spectrum workloads use each original response
once, four times and sixteen times. Only four are independent. The
background regions contain 12, 12, 41 and 36 circles respectively.

For each of the original 27 energy intervals, call
`Datasets.slice_by_energy(lo, hi)` for the entire list of observations.
Sum the 27 call times and include entry and exit of the region scope
once per sweep. Exclude preparation, result observations and disposal.
Report CPU time as well as elapsed time. Each size runs in a separate
process pinned to a single logical CPU with one numerical thread.

Use three arms in one interpreter per size. A and B run the original
methods. C adds only `accelerate_gammapy_regions()`. Warm up in ABC order
and time six rounds in all six permutations in lexical order. Use the
same bootstrap and decision rules as the full study with whole rounds
as replicates. No retries or exclusions based on time.

Require the same observations on every visit. Check names, counts,
background counts, both acceptances, masks, exposures, energy dispersion
and bin edges. Compare dtype, strides, flags, shape, bytes and selected
units. For the first, middle and last bins, check for independent regions
and compare digests of their protocol 5 pickle streams. Serialization
runs only on local output objects. No archives are unpickled. Check
warnings and require positive native counts for both region classes
in C only. These sweeps have no separate project vote.

```sh
bash docs/benchmarks/development338/scaling.sh 4 "$(mktemp -d)"
bash docs/benchmarks/development338/scaling.sh 16 "$(mktemp -d)"
bash docs/benchmarks/development338/scaling.sh 64 "$(mktemp -d)"
```
