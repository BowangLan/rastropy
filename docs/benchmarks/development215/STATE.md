# Precession test and x87 state

The [first integrated run](raw/ambient/full.log) had one failing test,
10,416 passing tests and 389 passing subtests. The failure occurred in
`test_all_five_standard_initial_flag_combinations_and_errno_match_genuine_post_state[3]`.
The [original test](raw/ambient/test_precession_nutation.py.txt) compares
a genuine PyERFA call, a cache miss and a cache hit. Its numerical matrix
checks passed. Its strict after-state comparison differed at byte 22
of the serialized state key. This is offset 12 of glibc's x86-64
`fenv_t`, the start of the x87 instruction pointer after the 10-byte key
prefix. The reported bytes were 0x00 and 0x4d. The failure log does not
identify every other differing byte or its cause.

The same unmodified precession test module [passed all 59 tests](raw/ambient/precession.log)
when run alone. A [reference-only investigation](state_control.py) compares
two original PyERFA calls restored from the same captured input, inserting
a one-millisecond pause before the second state read. It never imports
Rastropy. The [unseeded run](raw/state-control-unseeded.json) observed no
differences in 96 pairs. A long-double square root then provided a
[nonzero x87 pointer seed](raw/state-control.json) for another 96 pairs.
In 64 pairs the captured environments differed at offset 12 and other
x87 instruction or data metadata offsets. The matrices matched. The
pause deliberately creates an opportunity for rescheduling. These controls
show that metadata can vary even on the reference side. They do not
prove the cause of the original failure or rule out a cache defect.

The [controlled test](../../../tests/test_precession_nutation.py) now
starts the matrix of 32 exception-flag sets and three errno values
from glibc's default environment and asserts that the incoming instruction
pointer is zero. The test restores the caller's saved state on exit.
All original numerical, request-key, full after-state and cache-hit
comparisons remain. No output fields are masked and no production
precession or environment code changed. This is a tighter test fixture.
**Preservation of arbitrary nonzero incoming x87 metadata remains unresolved.**

To reproduce on this ABI, use separate processes and a spare logical CPU.
The count of different metadata images can vary.

```sh
O=docs/benchmarks/development215
taskset -c 2 uv run --locked --no-sync python -B "$O/state_control.py"
taskset -c 2 uv run --locked --no-sync python -B "$O/state_control.py" --seed-pointer
uv run --locked --no-sync pytest -q tests/test_precession_nutation.py
```
