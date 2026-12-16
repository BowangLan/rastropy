# Two-part dates in Kepler and Astroplan

Use `--scope time-scales` or `with rastropy.accelerate_time_scales()`
around existing Astropy code. The [example](../../../examples/kepler_windows.py)
keeps its Astropy imports. The [walkthrough](../../time-scales.md#predict-transit-windows)
downloads the pinned NASA catalog and saves the first 34,564 windows
in FITS. The Rust changes cover short calls, multiplication, division
and broadcast pairs. Original public time objects retain their own
format, state and caches.

## What changed

In the [full DR25 calculation](REPORT.md), constructing 11,879,565
timestamps took 0.451 s with the current scope, 1.067 s with the
previous scope and 1.918 s with Astropy. The paired speedup was
4.251× against Astropy and 2.364× against the previous code. Peak
process memory was 583 MiB with the current scope and 883 MiB with
Astropy. All three catalog sizes gained with stable stock controls.
CSV input and FITS serialization were outside these measurements.

Both Julian-date components, indices and cycles matched stock byte
for byte. The extended precision check found a maximum difference of
9.6 ps in the centered times. This tests the computation for parsed
inputs. It says nothing about the accuracy of the physical predictions.
The catalog includes false positives. The three sizes overlap and
predict events from known ephemerides. They add no votes to the
[ten-project mix](../../workflow-mix.md).

Astroplan’s [original tutorial](original.json) raised the expected
`NameError` at line 322 in four fresh processes. An adapted version
corrects two variable names. The [first adapted job](adapted01.json)
stopped on a stock observation that differed from the earlier
reference. We kept the failed check. The [supplementary job](SCHEDULE.md)
required one of the two previously observed stock signatures, then
the same observation within the entire run. It gave a 1.963× gain
over stock using both the observing and time scopes. The 1.021×
change from the previous combined scopes fell below the predeclared
5% threshold. The adaptation earns no speed vote for the original.

## Records

* [Protocol](METHOD.md), [paired estimates and resource use](REPORT.md),
  [interactive comparisons](results.html) and [proofs and gaps](PROOF.md).
* [First jobs](https://github.com/BowangLan/rastropy/actions/runs/49764173733)
  used [the measured code](https://github.com/BowangLan/rastropy/commit/6d63858b6cfd26185ba46e3f9b223d01bf2e0b71).
  The three Kepler sizes and the original schedule produced 112 worker
  records plus the single rejected worker from the adapted job.
* [Supplementary schedule](https://github.com/BowangLan/rastropy/actions/runs/49765728958)
  used [the slot observer revision](https://github.com/BowangLan/rastropy/commit/64bf508b8615ede83e3731c5a11005dea80d0b7d)
  with unchanged library code. Its 36 workers include four unscored checks.
  Each of the 16 observed combinations of target order and plot position
  occurred in all four configurations with matching pixels.
* Two local unscored records and twelve [stock-only processes](https://github.com/BowangLan/rastropy/actions/runs/49766641700)
  isolate the differing slot field. Their timings are excluded. There
  are 163 process records in total. The [manifest](hashes.json) binds
  the downloaded records and local diagnostics by SHA-256.

## Offline verification

Use the locked project environment from the repository root. The
reconstruction checks observations and provenance before timing, then
compares the stored chart and project results with the recomputed
statistics. The negative tests change inputs to the verifier in memory.
They include missing workers, inconsistent clocks, an altered Julian
word, a changed slot, the rejected stock history and a failed control.

```sh
study=docs/benchmarks/development282
export PYTHONPATH="$PWD:$PWD/docs/benchmarks/development277"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B -m checks.workflow_notes
node "$study/check_chart.mjs"
```

See the [arithmetic checks](PROOF.md) to rerun the solver, the deterministic
sample and the installed Astropy time tests. Recompute published timings
from the corresponding checkouts in a full clone with the earlier revision
available. A machine with the second stock signature will reject the first
adapted job by design. Use the [separate procedure](SCHEDULE.md) to compare
its slots. New timings describe the new machine only.
