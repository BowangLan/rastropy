# Six systems that had no AVX-512 machine

The [original comparison](METHOD.md) allocated systems by index
modulo five. [Job 4](https://github.com/BowangLan/rastropy/actions/runs/50807644294/job/156797371851)
was allocated an AMD EPYC 7763 without AVX-512F. It measured **zero**
periods and correctly wrote only a [hardware record](evidence/host4/hardware.json).
The original experiment remains incomplete regardless of this follow-up.

## What we know before the follow-up

We saw the three [sampled comparisons](../bls_wide/README.md) and the
original job 4 hardware record. We know the older Astropy answers
and costs for all stars. We had not inspected any complete new timing
result when writing this plan. Jobs 0 through 3 were still in progress
at the last check. An independent reconstruction counted **78,655,503
trial periods** per setting across the six absent targets. The six
targets in their original order are J1747+5529, J1513+7037, J1724+6044,
J0538+1953, Gaia14aae and J1905+3134.

## Separate follow-up

Use [a manual job](../../../.github/workflows/bls-six-systems.yml)
that checks out [the exact original measurement commit](https://github.com/BowangLan/rastropy/tree/d201c7f052232023ec630c3dbac08a110137a917)
and executes its unchanged job 4, with its original order, solver
builds, compiler, clocks, answers and trial counts. No work from
jobs 0 through 3 can be repeated or replaced.

Allow at most three additional manual machine allocations. Another
allocation is permitted only if the previous one completed successfully
and its **only** result was a hardware record lacking a required
instruction. Use the first eligible machine, regardless of model.
Stop after any eligible allocation, failure or timing, even if only
some workers finish. No automatic retries. Retain every hardware
record, all completed measurements and their job identities.

Report the initial experiment by itself, then the separate six-system
result. Present a combined 33-star result only if every original visit
on jobs 0 through 3 and all 96 missing visits pass the original
source, numerical and route checks. Keep the original job strata,
10,000 matched resamples, seed, estimators, repeat controls and
[decision thresholds](METHOD.md#decision-rule). For a single job take
the columns of the original stratified draw matrix for its systems.
Keep each CPU model and its results visible. A qualifying combined
result can inform a new build only after confirming the selected
dispatch on compatible hardware. Document any change of default
separately. The combined comparison uses a different allocation and
cannot establish performance on CPUs lacking AVX-512F.

## Reconstruct the comparison

The [reference reader](reference.py) checks the outputs from all four
Astropy studies, including period grids and every tied mask. The
[journal verifier](verify.py) also checks the scheduled order, source
identity, build flags, native test log, worker times and trial counts.
With full Git history and [the locked environment](../../../README.md#install-with-uv),
reconstruct the answers independently of any new timing.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.bls_complete.reference
```
