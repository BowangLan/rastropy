# Does only the intended box least squares work use AVX-512?

This is a dispatch and agreement check. It produces **no timing
comparison**. The [complete searches](../bls_complete/METHOD.md)
and the [separate six-system rule](../bls_complete/SIX.md) govern
the performance decision.

## Hypothesis

Only the measured weighted settings can be considered for the
wider path. Keep both ordinary unit-weight searches on AVX2.
The [33-system comparison](../bls_complete/README.md) cleared the
CPU threshold for both weighted settings. Neither equal-weight total
cleared it. The [complete decision](../bls_complete/analysis.py)
therefore advances only those two settings to this qualification.

The distinction is internal. The actual inverse variances presented
to the Rust kernel select the numerical bounds. An explicitly supplied
vector of unit errors can use the unit filter. A vector of constant
nonunit errors uses the general weighted formula when its input bounds
allow it. The code does not switch objectives, rescale errors, change
the selected observations or alter grid membership to enable a route.

## Check before enabling the path

Use the instrumented build with `--cfg rastropy_bls_wide_trial`
to count the wide dense periods separately for **each** call.
Preserve the earlier Rust path for the ordinary build until the check
succeeds on physical hardware. Use the same project sources,
compiler, settings, system and wheel preparation in both builds.
Check the preconditions in the [numerical argument](../bls_wide/PROOF.md)
and keep the [weighted bound](../weighted_bls/PROOF.md).
Check the compiler target, release profile, flags and native libraries.

The [workflow](../../../.github/workflows/bls-dispatch.yml) requests
three Linux x86-64 machines. Record all three allocations, including
machines without AVX-512F. The [native tests](../../../rust/src/bls/unit/wide.rs)
must exercise the actual instructions when the system supplies them.
On every machine, replay the [sampled ZTF periods](../bls_wide/METHOD.md)
on stock Astropy, then two installed Rust builds, in three independent
processes. Compare every pass with the frozen
[reference](../bls_wide/evidence/host0/cases00.json.xz).
Check all arrays, grid order, time series and error inputs, first peak,
tie count, winning mask, model state, layouts and binding restoration.
Require every scoped fit to reach Rust with one worker.

Each pass has 33 systems × two bands × four settings × 8,192 trials,
or 2,162,688 periods. The [independent count](../bls_wide/study.py)
uses the lengths, weights and grid geometry, before reading the counter.
The count must be **zero on every unweighted call**. It must match
the eligible dense subset of each weighted call, 539,182 periods per
score in total on supported hosts and zero on others. Each of the
four settings has another 1,490 sparse periods. The counter tracks
complete periods assigned to a wide plan, excluding sparse work.
It does not count hardware instructions.

Run both the [unit](../bls_screen/stress.py) and
[weighted](../weighted_bls/stress.py) boundary suites for both
objectives after these checks in each Rust process. Each weight
choice uses 8,192 constructed grids with 172,808 periods per score.
Check the period positions with no fit, the whole-call decline and
the defined values on valid subgrids. Undefined companion bytes
cannot establish agreement at an invalid fit.

The no-fit mask comes from **that host's** Astropy calls. An early
rehearsal passed the numerical comparisons and failed a check against
fixed counts copied from a different build. Even the earlier Linux x86
reports have [4,647](../doctor_check/7/x86312.json) and
[4,646](../doctor_check/7/x86313.json) missing weighted fits.
Require both Rust processes to see identical Astropy inputs, no-fit
positions and all seven defined output columns on the same host.
Fingerprint them in call order, in addition to the byte comparisons
and decline checks in each differential test. Preserve counts per
host along with the digests.

Require a successful check on at least one AVX-512F host and a
separate successful check on an AVX2-only host. The latter may
be local. If the three hosted allocations all lack the wider
instructions, retain them and keep the default unchanged pending
a compatible host. Require all selected machines to pass. This study
cannot certify every compiler or processor. Validate any subsequent
default change in its own build. The selection may disable an
experimental path but can never authorize unsupported instructions.

## Reproduce

Use a fresh output directory on Linux x86-64 with Rust 1.100.1 and
uv 0.13.13. Run at the recorded Git revision.

```sh
bash docs/benchmarks/bls_dispatch/verify.sh /tmp/check-routes
```

The script installs a locked Python 3.12 environment and builds wheels
in the new directory. `records/result.json` identifies the sources,
hardware, tests, per-file digests and observed wide period count.
Inspect `counted.json` for the individual counts.
