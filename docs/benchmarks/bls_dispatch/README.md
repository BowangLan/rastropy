# Which eclipse searches use AVX-512?

When a model includes measurement errors, the [source build](../../../README.md#install-with-uv)
can now use AVX-512F for eligible dense periods on Linux x86-64.
No change to the Astropy call is needed. The [downloadable previews](../../wheels.md)
from `730d964` predate this change. They use AVX2 on the same machines.

The [complete-grid comparison](../bls_complete/README.md) measured
the change in **Rust** on 33 ZTF binaries. With the same reported
errors, switching from AVX2 to AVX-512 reduced CPU time from **23.17 to 21.17
minutes** for likelihood and **23.46 to 21.77 minutes** for depth
signal-to-noise. Neither equal-weight comparison cleared the 5%
threshold. Both stay on the narrower path. For comparisons with
Astropy, see the [weighted searches](../weighted_bls/README.md).
Keep the weights appropriate to the data. They can change which
period wins.

## What decides the path?

The existing [dense search](../../../rust/src/bls.rs) first checks
its numerical assumptions. On Linux x86-64, AVX-512F requires the
intrinsics in Rust 1.89 or newer and runtime support for AVX2, FMA
and AVX-512F. The compiler and CPU guards both apply. A supplied
array of unit errors still gives unit inverse variances. Eligible
nonunit weights use the [weighted bound](../weighted_bls/PROOF.md).
Sparse trials keep the sparse code. Other machines, unsupported
inputs and small calls retain their previous routes.

The wider code folds more samples together, then accumulates them
in input order. The rejection test works with bounds. Scalar
binary64 code evaluates the surviving boxes in order, including
ties. The [numerical argument](../bls_wide/PROOF.md) is conditional
on the domain, rounding and instruction assumptions. The machine
checks below exercise real configurations. They cannot establish
equivalence for all processors, compiler versions or inputs.

## Before enabling the path

The [qualification run](https://github.com/BowangLan/rastropy/actions/runs/50833555061)
used [`c83ef63`](https://github.com/BowangLan/rastropy/tree/c83ef63dfae2b4faef5d8212f0ec6c9cf66fe946).
On each system we checked stock Astropy, an ordinary Rust build
and a second Rust build that enabled the wide path and counted the
periods routed to it. Each pass used **2,162,688 sampled periods**
across all 33 binaries and both bands, including sparse periods.
The table reports the instrumented build. Each host passed the
27 native BLS tests.

| CPU | AVX-512F | Equal weights, both scores | With errors, likelihood | With errors, depth SNR |
|---|---|---:|---:|---:|
| [Intel Xeon 6975P-C](evidence/trial/dispatch-0/counted.json) | Yes | 0 | 539,182 | 539,182 |
| [AMD EPYC 7763](evidence/trial/dispatch-1/counted.json) | No | 0 | 0 | 0 |
| [AMD EPYC 9V45](evidence/trial/dispatch-2/counted.json) | Yes | 0 | 539,182 | 539,182 |
| [Local AMD EPYC virtual CPU](evidence/trial/local/counted.json) | No | 0 | 0 | 0 |

On all four systems the three processes agreed with the fixed
[Astropy reference](../bls_wide/evidence/host0/cases00.json.xz).
The measured counts matched the independent prediction on every
call. Each Rust build also checked **691,232** constructed periods
against the same machine's Astropy for boundaries, absence of
valid fits, delegation and defined output values. Undefined fields
on periods without a fit are excluded. A local run on a development
checkout was excluded from the evidence. The local records here
come from a separate clean checkout of the measured revision.

## Verify

The [method](METHOD.md) describes how to build the two configurations.
The [registry](trial.json) binds the job numbers, source revision and
file digests. To check every archived observation without running a
benchmark, use the repository environment.

```sh
uv run --locked --no-sync python -m docs.benchmarks.bls_dispatch.replay --series trial --git
uv run --locked --no-sync python -m pytest -q tests/test_bls_dispatch*.py
```

The first command needs the measured commit in Git. The ordinary
build contains no trial counter. In the source build after qualification
the diagnostic compiler flag adds the counter without changing the
selection rule. Use the recorded revision for each reproduction.
