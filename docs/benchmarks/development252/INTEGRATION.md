# Integration status

**The complete suite has one unresolved failure.** The original
[log](raw/complete.log) and [test report](raw/complete.xml) record
19,940 passing tests, 389 additional passing subtests, two skipped
modules, 11 warnings and one failure. The skipped modules require
CCDProc. [The separate CCDProc environment](raw/consumer.log) passed
772 tests. The [focused installed-wheel run](raw/focus.log) passed
1,548 tests, including all 155 new exposure and constructor cases.

The failure occurs at [the exact after-state comparison](../../../tests/test_guard_ambient.py#L98)
for the legacy time-series binning guard. It reports byte 22 at 0x00
afterward and 0x10 before the guard. This byte belongs to the x87
instruction pointer on this host. The traceback identifies the first
different byte. It does not establish that this was the only difference.
The guard runs without any TDB conversion in this test.

## Controls

The [control driver](control.sh) runs the [earlier diagnostic](guard_witness.py)
in a new process for each of two wheels, then the original test file.
It also runs a [C program](fenv_control.c) independent of Python.
The [raw summary](raw/extra.json) derives from every recorded image,
including trials with lost history at input.

| Observation | Previous wheel | Current wheel |
| --- | ---: | ---: |
| Isolated guard test file | 19 passed | 19 passed |
| Immediate guard comparisons with differences | 5 / 384 | 9 / 384 |
| Adjacent captures with differences | 1 / 384 | 0 / 384 |
| Direct restores with differences | 0 / 384 | 0 / 384 |

The [previous](raw/previous.json) and [current](raw/current.json)
diagnostics detected differences at key offsets 22–26 and 28–33
around the immediate guard. The two controls including a sleep
changed state in every trial and also changed a byte outside that
range. They are reported separately from the direct comparison.

The [C observations](raw/fenv.csv) recorded changes in 124 of 1,024
trials with a busy interval and no intervening restore. They occurred
at environment offsets 12–16 and 18–19, overlapping the changes above
after accounting for the ten-byte key prefix. The other three C
conditions each had zero changes in 1,024 trials. This demonstrates
variability without loading the extension. Neither the independent
control nor the earlier wheel determines the cause of the individual
suite failure. The isolated passes do not cancel that observation.
No test, state field or comparison tolerance has been relaxed.

## Additional checks

* All [221 Rust tests](raw/rust.log) and [Clippy](raw/clippy.log) passed.
  The floating-point admission check for the new native digest was
  first run in a [staged copy](raw/qualify.log) with 960 passing tests.
* The [independent rebuild](raw/rebuild.json) reproduced 75 installed
  files from the source distribution. The shared version is 0.13.0.
  The wheel, source and native hashes in [the audit](AUDIT.json)
  distinguish this development build.
* [Upstream](upstream.py) ran all 16 installed Astropy time test files
  in three fresh processes. [Original](raw/upstream-stock.xml),
  [scoped](raw/upstream-scoped.xml) and [direct binding substitution](raw/upstream-local.xml)
  had identical outcome sequences by test name.
  See the [scope of this check](PROOF.md#behavioral-evidence).
* [Survey checks](raw/recurrence.json) compare 107 selected callable names
  accounting for 2,581 of 2,848 static call sites. They include 90
  shared objects and 17 distinct objects. The 214 comparisons cover
  the sampled behaviors. The scan does not estimate native runtime.
* [Adversarial verifier tests](raw/harness2.log) cover forged data,
  trial order, the stock control and the confidence threshold. Both
  the original and final verifier test runs are retained.

The timing audit requires the exact observed failure and records
`full_suite_green=false`. The separate strict integration check
explicitly exits nonzero. From the repository root, run

```bash
uv run --locked --offline --no-sync python -B docs/benchmarks/development252/verify.py --strict-suite
```
