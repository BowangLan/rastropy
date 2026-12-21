# Can the same CPU check more eclipse windows at once?

The ordinary Linux x86-64 wheel uses AVX2 on supported dense
Astropy searches. An experimental build processes eight observation
times per group and tests 16 possible box starts per comparison using
AVX-512F. The period grid, bin decisions and final scores stay in
binary64. [Why a tie must survive](PROOF.md) ·
[How we compare the two builds](METHOD.md)

| Work per vector | Existing AVX2 | Trial AVX-512F |
|---|---:|---:|
| Phase folds | 4 observations | 8 observations |
| Score bounds | 8 windows | 16 windows |

These counts describe instructions. They do **not** predict a speedup.
Accumulating observations in order, exact scoring and work in Python
still take time. See [the previous complete grid comparison](../bls_screen/README.md)
for measured search times against stock Astropy.

## What is being tested?

Before measuring complete grids, select 8,192 existing periods per
frequency range on [each of 33 ZTF systems](../keller_sample/README.md).
Repeat the same searches using both objectives, each with and without
the reported magnitude errors. All four variants must reproduce the
Astropy arrays, first maxima and eclipse masks on their own inputs.
Results across variants can differ.

The 2,162,688 trials in one pass comprise 2,156,728 eligible dense
periods and 5,960 sparse periods. The [study code](study.py) computes these
counts from the data and verifies the counter from the experimental
build. The ordinary build has no such counter.

The trial is disabled in ordinary builds. To check [the numerical
bounds](bounds.py) and [the design](../../../tests/test_bls_wide_design.py)
use the [locked uv environment](../../../README.md#install-with-uv).

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_wide.bounds
uv run --locked --no-sync python -m pytest -q tests/test_bls_wide_design.py
```

## Reproduce the hardware check

From a clean checkout of the [measuring workflow](../../../.github/workflows/bls-wide.yml)
revision on Linux x86-64, use Rust 1.100.1 and uv 0.13.13.
Each command needs a fresh output directory. The script creates it.

```sh
bash docs/benchmarks/bls_wide/measure.sh /tmp/bls-wide-practice practice
bash docs/benchmarks/bls_wide/measure.sh /tmp/bls-wide-measure measure
```

The untimed rehearsal uses two systems and 257 frequencies per range.
On CPUs without the required features, the trial build must record
zero wide periods in rehearsal. The second command records only hardware
status on such machines. On compatible machines, it first runs the
native edge-case tests. The [journal](run.py) preserves every worker
launch, and the [worker](worker.py) checks the returned arrays and
caller state outside the timing intervals.
