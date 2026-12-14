# Integration and test limits

**The full installed-wheel suite has one failure.** Its [original
log](raw/complete.log) and [test report](raw/complete.xml) record
20,116 passes, 389 additional passing subtests, two skips for CCDProc,
11 warnings and one failed check. The [default time-series guard
comparison](../../../tests/test_guard_ambient.py#L98) reported
byte 22 of the state key as 0x00 after the guard and 0x10 before.
This is the first differing byte, part of the x87 instruction
pointer on this host. The operation uses no MJD conversion. A
previous build showed this failure in the legacy guard. We preserve
the current failing run and separate the time benchmarks from
release qualification. The strict suite check exits nonzero.

## Installation and tests

All [222 Rust tests](raw/rust.log) and [Clippy](raw/clippy.log) passed.
The new binary qualified under the existing MAD floating-point checks
in a [staged copy](raw/qualify.log) with 960 passing cases. The
[independent rebuild](raw/rebuild.json) reproduced all 75 installed
package files from the source distribution. Both development wheels
carry version 0.13.0. Consult [the audit](AUDIT.json) for the exact
package and native digests.

The [installed-wheel tests](raw/focus.log) passed 1,724 cases, including
170 [MJD](../../../tests/test_mjd_batch.py), 155 [exposure](../../../tests/test_exposure_time.py)
and 220 [native buffer](../../../tests/test_native_buffers.py) cases.
The [CCDProc environment](raw/consumer.log) passed 772 tests. Suites
overlap, so their totals should be read separately.

## Upstream results

The [driver](upstream.py) ran all 16 installed Astropy time test files
offline. The stock and scoped processes retain Astropy imports. The
third process substitutes Rastropy's local Time class for the direct
binding in 15 modules after collection. Existing default arguments,
objects made during collection and indirect imports can still use
Astropy. No Rust dispatch was observed in the upstream suite.

| Configuration | Stock | Scoped | Local |
| --- | ---: | ---: | ---: |
| Original Hypothesis deadlines | [960 passed](raw/upstream-stock.log) | [958 passed, 2 failed](raw/upstream-scoped.log) | [960 passed](raw/upstream-local.log) |
| Deterministic examples, no deadline | [960 passed](raw/properties-stock.log) | [960 passed](raw/properties-scoped.log) | [960 passed](raw/properties-local.log) |
| Both recorded failing examples alone, no deadline | [2 passed](raw/examples-stock.json) | [2 passed](raw/examples-scoped.json) | [2 passed](raw/examples-local.json) |

Every complete upstream run had 23 skips, nine expected failures and
six remote cases deselected. The second row used `derandomize=True`
and no example database. It retained the original assertions. All
three modes produced identical outcome sequences by test name in
that row. The two extra warnings there concern pytest assertion
rewriting of already imported Hypothesis modules.

In the initial scoped run the TT timedelta round trip took 488.58 ms,
then 0.92 ms in Hypothesis's immediate check. The mean sidereal time
latitude check took 359.27 ms, then 9.90 ms. Both initial values
exceeded the 200 ms deadline. The [explicit example replay](examples.py)
checks the exact arguments against the original traceback and uses
the upstream test bodies and IERS-B data. The separate runs establish
the observed assertion outcomes. The initial timeouts remain failures.

## Time-series guard

The [control](control.sh) observes an existing independent issue
with volatile x87 instruction and data history. For each wheel a
fresh interpreter runs [the guard diagnostic](guard_witness.py),
then another runs the original guard tests. A [C program](fenv_control.c)
observes the processor without loading Python or Rastropy. The
[summary](raw/extra.json) includes every captured state.

| Observation | Previous wheel | Current wheel |
| --- | ---: | ---: |
| Isolated test file | [19 passed](raw/previous.log) | [19 passed](raw/current.log) |
| Immediate guard differences | 9 / 384 | 5 / 384 |
| Adjacent capture differences | 1 / 384 | 0 / 384 |
| Direct restore differences | 2 / 384 | 0 / 384 |
| Sleep differences, with or without guard | 384 / 384 each | 384 / 384 each |

The immediate comparisons have differences at offsets 22–26 and
28–33 across trials. In the [C observations](raw/fenv.csv), 211
of 1,024 trials with a busy interval and no restore changed at one
or more of offsets 12–16 and 18–19. These overlap the guard trace
after the ten-byte key prefix. Each of the other three conditions
recorded zero differences in 1,024 trials. This shows volatility
independent of the extension. It cannot assign a cause to a particular
test failure or prove complete ambient-state preservation.

## Coverage checks

[Public-code comparisons](raw/recurrence.json) check 107 selected
callable names at 2,581 of 2,848 static call sites. They include 90
shared objects and 17 distinct objects. The 214 sampled comparisons
cover specific behaviors only. Static counts do not measure the
native share of execution or population coverage.

All 44 [verifier tests](raw/harness.log) passed. They include tampered
output, wheel identities, trial order, unbalanced or missing rounds,
dispatch changes, nonmonotone clocks, the control and the lower-bound
rule. The audit can preserve unresolved failures. To require a green
project integration suite, run the strict check from the repository root.

```bash
uv run --locked --offline --no-sync python -B docs/benchmarks/development253/verify.py --strict-suite
```
