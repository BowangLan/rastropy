# Integrated test observations

The [first complete run](raw/suite.log) passed 10,489 tests and 389
subtests. One test failed in the time-series reduction guard. Its name was
`test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno[legacy]`.
In the serialized native state image, byte 22 was 0x10 before and zero
after a guard call. The test compares the entire state including errno.
The short pytest trace identifies the first difference only.

The [serializer](../../../rust/src/pnm06a_cache.rs) uses a ten-byte prefix.
The failure therefore involves offset 12 of the captured glibc x86-64
floating-point environment, in the x87 instruction pointer. This test
exercises the [time-series guard](../../../src/rastropy/_timeseries_scope.py).
It does not perform a radius search.

A [separate control](ambient_control.py) used libm through ctypes without
importing NumPy, Astropy or Rastropy. It obtained a nonzero x87 instruction
pointer, restored that image, set errno to 33 and read the environment twice.
For 128 consecutive pairs, all images agreed. With a one-millisecond pause
between reads, all 128 pairs differed at offset 12 and several other bytes.
errno remained 33 in every pair. See the [record](raw/ambient-control.json)
and the [previous independent PyERFA control](../development215/STATE.md).
These observations show that ordinary program execution can change the
metadata independently of a library guard. They do not identify the exact
cause of the integrated failure.

The unchanged guard tests, adjacent grouped reduction tests and precession
tests [passed together](raw/current-integration.log) on the corrected
wheel. The [complete rerun](raw/current-full.log) on that wheel passed
10,518 tests plus 389 subtests, including the original guard test. The
rerun used logical CPUs 0 and 2, while the first run used 1 and 2.
The only production change concerned alignment of radius inputs, and
there is no evidence that it affected the guard. No state fields were masked. No time-series guard or floating-point
environment code was changed. The comparison of **arbitrary nonzero x87
metadata remains unresolved**.

## Reproduction

```sh
O=docs/benchmarks/development216
uv run --locked --no-sync python -B -S "$O/ambient_control.py"
uv run --locked --no-sync python -m pytest -q tests/test_guard_ambient.py
```

The control is specific to glibc x86-64. Results can depend on scheduling.
For a full comparison see the [initial test receipt](raw/full.xml) and
the [corrected wheel receipt](raw/current-full.xml). The saved launchers
record the local paths used for optional Lightkurve and Kepler fixtures.
