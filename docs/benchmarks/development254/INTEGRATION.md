# Validation on the installed wheel

The [full installation run](raw/complete.log) passed 20,306 tests
and 389 subtests, with two skips and 11 warnings. The two CCDProc
modules ran in their own environment. An isolated time-series check
below failed on the same wheel, so the strict audit remains red.
An [independent build](raw/rebuild.json) from the source distribution
reproduced all 76 package files, including the native extension.

## Compatibility checks

The [native suite](raw/rust.log) passed 223 tests and
[Clippy](raw/clippy.log) completed. A [staged run](raw/qualify.log)
qualified the native hash under the existing 960 MAD checks.
[Focused tests](raw/focus.log) passed 1,913 cases against the wheel.
[CCDProc environment tests](raw/consumer.log) passed 772 cases.
Some tests overlap across runs. Each count describes a specific run.

Of the focused cases, 187 exercise [observer operations](../../../tests/test_observer_time.py),
222 [native buffer access](../../../tests/test_native_buffers.py),
155 [exposure indexing](../../../tests/test_exposure_time.py),
170 [MJD conversion](../../../tests/test_mjd_batch.py),
402 time scale paths and 192 datetime64 input cases.
An additional [24 seeded sky cases](raw/sky.log) exercise site and
source coordinate extremes, including both poles. An early test
fixture used a single angular unit for all three components of a
position with distance. Astropy rejected that input before either
candidate ran. The [final cases](test_sky.py) use explicit angular
and length quantities.

[At capacity](raw/stress.json), 262,144 input rows with 65,536 different
date pairs in six dimensions matched original Astropy in both modes.
This checks UT1 words, offset, output MJD, Greenwich apparent angle,
layout and mutability. The observer frame path has its own separate
evidence. See [the proof obligations](PROOF.md).

## Astropy's time tests

The [upstream driver](upstream.py) uses all 16 installed test files
for Astropy time. The first process keeps unmodified imports. The
second activates the scoped methods. The third changes direct Time
bindings in 15 collected modules. Previously created objects, defaults
and indirect bindings may still reference the original class.
Hypothesis used deterministic examples, no database and no deadlines.
Six network cases were deselected. [Stock](raw/stock.log),
[scoped](raw/scoped.log) and [local](raw/local.log) runs each passed
960 tests, skipped 23 and recorded nine expected failures. The audit
checks equality of individual named outcomes. These tests did not
enter Rust time paths. The real-file and focused tests check dispatch.

## Time-series state discrepancy

The [isolated run](raw/current.log) failed the default
[read-only check](../../../tests/test_guard_ambient.py#L98). The first
different byte of the processor state key was 22, changing from 0x10 to
0x00. It is part of x87 instruction history. The prior wheel passed its
[isolated run](raw/previous.log). The tested sequence captures a state,
enters a time-series guard, and captures another state. No observer
calculation runs there. The strict verification command rejects the
archived failure even if other checks pass.

A [separate experiment](guard_witness.py) measures legacy, default and
pipeline modes, 128 trials per mode for each treatment. The entries
are counts of changed state keys per 384 trials, including any failed
attempts to seed a nonzero instruction pointer.

| Operation | [Previous wheel](raw/previous.json) | [Current wheel](raw/current.json) |
| --- | ---: | ---: |
| Consecutive captures | 2 | 1 |
| Guard | 4 | 10 |
| Explicit restoration | 0 | 0 |
| Sleep | 384 | 384 |
| Guard and sleep | 384 | 384 |

[Independent C code](fenv_control.c) without Python or Rastropy
compares floating-point environments after an x87 instruction.
Of 1,024 trials per configuration, [318 changed](raw/fenv.csv)
during a busy loop. The other three configurations, adjacent
observations, explicit restore, and busy loop plus restore,
produced zero differences. Of the 318, 99 occurred without a thread
switch reported by the surrounding resource counters. Three of ten
guard changes on the current wheel also lacked a recorded switch.
The host can lose instruction history independently. This does not
establish the cause of any particular failed assertion, rule out
a guard defect, or justify suppressing the differences. These results
leave complete processor-state preservation unresolved.
