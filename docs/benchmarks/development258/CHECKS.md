# Verification record for the index lookup build

The measured source is [77f9472](https://github.com/BowangLan/rastropy/commit/77f947249e1170c63461138c96fbc6225c8540fb).
The installed release wheel used CPython 3.12.16, Astropy 7.2.4, NumPy
2.5.5 and PyArrow 23.0.0 on Linux x86-64. All checks below describe specific
runs. A passing subset does not cancel a failing test.

| Check | Outcome |
|---|---|
| Locked Rust tests and Clippy with warnings denied | 234 passed, Clippy clean |
| Python index and native buffer tests, including benchmark audit | 404 passed |
| Private statistics checks with the exact new native binary and libm | 982 passed |
| Installed-wheel [upstream replay](upstream.json) | 663 passed in each role with matching ordered outcome hashes |
| [H.E.S.S. and Gammapy](hess.json) | Matching results, index state, warnings and error in separate processes |
| [Finite differential run](stress.json) | 510 comparisons, including 128 missing batches and 365,782 returned labels |
| Installed-wheel full run with optional Lightkurve profile | 21,404 passed, 1 failed, 2 skipped, 389 passing subtests |
| Separate CCDProc 2.5.1 profile for the two skipped modules | 378 passed |
| Separate guard, benchmark, buffer and lookup tests | 576 passed |
| [Public CI for the measured source](https://github.com/BowangLan/rastropy/actions/runs/49308496976) | All three jobs passed. Python 3.11 and 3.13 use the portable profile. Python 3.12 recorded 20,392 passes and 992 skips in its main run, including runtime-specific qualifications. |
| Release artifacts | Installed binary matches the development build. Source archive check verified 151 files. |

## Scope of the failures

On the measured wheel the pipeline parameter of
`tests/test_guard_ambient.py::test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno`
failed at line 98 after the read-only time-series guard. The first
reported difference was byte 22, where the expected value was 0x10 and
the observed value was zero. This offset is in x87 instruction metadata.
There is an [existing history of mismatches](../../default-mean.md).
The focused run passed all 576 tests, which establishes neither a cause
nor a fix. Complete floating-point environment parity remains open.
This probe calls the binning guard and does not execute table lookup.
None of the ZTF comparisons measures time-series binning.

In a prior local suite using the first index build, the benchmark worker's
integrity check raised `RuntimeError` while the runner was being edited.
That run ended with 21,381 passes, one failure and two skips. Its benchmark
test module passed all 153 checks separately. With the final sources held
fixed the worker test passed in the full suite. No timings from the
development trials enter the reported journal.

## Reproduction

Use the [locked setup](METHOD.md) and the [domain and upstream commands](PROOF.md).
The main CI and optional profiles have different available dependencies.
Strict native state tests can be skipped on unqualified builds. The native
fingerprints below are provenance for one local build. Rebuilding from
source on another system need not produce byte-identical binaries.

```sh
export PYO3_PYTHON="$PWD/.venv/bin/python"
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
uv run --locked --no-sync python -m pytest -q tests
uv run --locked --no-sync python -m pytest -q tests/test_index_lookup*.py tests/test_native_buffers.py
uv run --locked --no-sync python docs/benchmarks/development258/stress.py
```

The [stress test](stress.py) enumerates all 126 nonempty binary vectors
through length six and samples 96 cases for each width from one to four.
It compares key and label bytes, column attributes, warnings, scalar types,
ordered row bytes, exact exceptions and successful native dispatch. The
wheel replay and editable build emitted the same JSON. This enumeration
has finite bounds. It is separate from the conditional [proof](PROOF.md).

| Local artifact | SHA-256 |
|---|---|
| Native extension | `1efe65957204befa9375d9d09efc2ce1ea4839cfcfd513fdf5a81ce0ea881f49` |
| Wheel | `36ca5024cbc6d2b08ac1aef6c6629b142503d1412240eecbcd31697ec05e73e9` |
| Source archive | `0853c78ac5a5ab659b1ed1dc0ae9828709017ff23abc4d844e8316047514b405` |

## Control for the unresolved state mismatch

[The diagnostic](ambient_control.py) uses the strict guard test's fixture,
the same wheel and CPU 1. It runs 2,048 trials per condition in rotating
order after the ZTF study, outside any benchmark worker. It restores a
genuine nonzero input before every trial, compares all 46 bytes before
and after and records changed offsets without recording addresses.
The fixture input matched on every trial. No observation is discarded.

| Condition | Changed comparisons |
|---|---:|
| Immediate second capture | 1 / 2,048 |
| Python loop without the guard | 160 / 2,048 |
| Actual pipeline guard | 22 / 2,048 |
| `time.sleep(0)` without the guard | 1,015 / 2,048 |

All [observed changes](ambient.json) were confined to byte offsets 22–33.
These differences occurred even without a guard. The comparison windows
differ in duration and work, so their rates do not isolate the cause of
the full-suite failure. The diagnostic keeps the strict test intact.
Run `taskset -c 1 uv run --locked --no-sync python
docs/benchmarks/development258/ambient_control.py` on a supported host.
The affected offsets and counts can vary.
