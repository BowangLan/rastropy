# Verification of repeated-exposure transforms

[Scope and assumptions](PROOF.md) · [Input and measurement plan](METHOD.md)
· [Six-region worker records](raw/cells.jsonl)

## Public data

The import-only comparison matched the fresh Astropy results for
**4,498,894 detections** across six distinct NEOWISE sky cells.
The two programs used stock and local public imports respectively.
Each file ran in separate processes. All six local records contained a
Rust solar-position call and a Rust ICRS to GCRS call. Angular separation
delegated to Astropy. Both the input coordinates and every output angle
were checked at their original precision. The local public classes were
checked by their own expected names. These differences in class identity
remain observable. No acceleration context was active.

The primary comparison used the [fixed-observer release build](https://github.com/BowangLan/rastropy/commit/83c7265ea21f854eb161f32c0761fbd39b303223).
Running the six local jobs again with the [observer array extension](https://github.com/BowangLan/rastropy/commit/b989467c17eebb04f5c4efd368ef741b21fb1c3e)
returned identical records, including the numerical state, array hashes
and route counts. The two builds differ only in Python within the library.
Replaying the same geocentric files is a regression test. The ground
observer cases are covered separately below.

## Tests

| Check | Observation |
|---|---|
| [Rust unit tests](../../../rust/src/apparent.rs) | 252 passed across the crate. Format and Clippy checks passed. |
| Native statistical qualification | 982 passed with six warnings before admitting the binary hash. |
| Original focused run | 531 passes on transforms, observing scopes, native buffers and observing benchmark checks. |
| Extended installed wheel | 588 passes including 24 extra site cases and 33 journal tests. |
| [CCDProc](../../../tests/test_ccdproc_exposure.py) | Both CCDProc modules ran in a separate dependency profile, with 378 passes. |
| [Public API survey](../../../checks/public_api/README.md) | 13 harness checks passed and both backends matched for 260 names each. The dispatch report matched the checked-in file. Only three automatic examples reported Rust. |
| [Optional Astroplan site tests](test_astroplan.py) | Eight passes with the extended installed wheel, including two sites, three angle bounds configurations and missing bounds. |

The first local implementation returned the same angles but failed
24 state comparisons. Constructing Astropy's generic frame also formats
the default time. The corrected direct path preserves that cache entry.
Mutation testing sets writeability on the retained Time object because
a second descriptor access would make it read-only again.

The [upstream runner](../development262/upstream.py) produced matching
test names and outcomes for both builds. Its four reports were
byte-identical across builds. Astroplan 0.10.1 had 86 passes
([stock](raw/astroplan-stock.json), [scoped](raw/astroplan-scope.json)).
The selected Astropy 7.2.4 coordinate modules had 137 passes, three skips,
one expected failure and 30 deselections in each mode
([stock](raw/astropy-stock.json), [scoped](raw/astropy-scope.json)).
The tests used offline IERS data and excluded remote tests. These runs
check compatibility. They do not show that each test used the new kernel.

## Floating-point environment

The full installed-wheel run for the timed build had 22,366 passes,
**two failures**, two skipped CCDProc modules and 389 passing subtests
with the optional Lightkurve profile. The [strict tests](../../../tests/test_guard_ambient.py)
found a difference in the saved environment after the pipeline guard
and after the passive disable check. In both [failure excerpts](raw/guard-failures.txt),
the first differing byte was 22, with observed value 0 and expected
value 16. A separate run of the same guard module on that wheel passed
all 19 tests. The original failures remain part of the result.

The extended wheel had **22,424 passes and one failure**, two skipped
CCDProc modules and 389 passing subtests in the same dependency profile.
The [pipeline guard failed again](raw/site-guard-failure.txt) at the same
assertion and byte. The passive disable case passed. A separate run of
the guard module passed all 19 tests on this wheel too. The two builds
have identical native libraries and time-series guard source. The
[hosted checks](https://github.com/BowangLan/rastropy/actions/runs/49414635472)
on Python 3.11, 3.12 and 3.13 passed using the CI profiles. Those checks
do not resolve the local failures.

The [serialized key](../../../rust/src/pnm06a_cache.rs) has a ten-byte
prefix followed by the 32-byte environment. Byte 22 is at offset 12
in [glibc's x86-64 layout](https://codebrowser.dev/glibc/glibc/sysdeps/x86/fpu/bits/fenv.h.html),
the first byte of the x87 instruction pointer field. The [standalone
control](ambient.c) asserts the layout at compile time. It uses only the
system C library and libm. It restores one saved environment with nonzero
instruction history before each sample, verifies that entire input, runs
one of four operations in rotating order and captures the result.

| Operation | Valid inputs | Changed images | Zero instruction pointer |
|---|---:|---:|---:|
| Immediate capture | 1,024 | 0 | 0 |
| Integer loop | 1,024 | 92 | 92 |
| Scheduler yield | 1,024 | 10 | 10 |
| 100 µs sleep | 1,024 | 943 | 943 |

All [observed changes](raw/ambient.json) were within environment offsets
12–24, including fields beyond the instruction pointer. No changes
appeared in the control word, status word, MXCSR or errno. This
demonstrates that instruction metadata can change on this machine even
in a process with no Python or Rastropy. It cannot identify the cause
of either failed test. See the [earlier observations](../../default-mean.md).
Full hidden-state equivalence is unresolved. No test or comparison
was relaxed. The catalog workflows do not call the time-series guard.

Run this separate diagnostic on glibc x86-64. The sample counts are
machine-dependent. The recorded build used GCC 13.3.0.

```sh
mkdir -p benchmark-results
cc -std=c11 -O2 -fno-fast-math -frounding-math -Wall -Wextra -Werror \
  docs/benchmarks/development263/ambient.c -o benchmark-results/ambient -lm
taskset -c 1 benchmark-results/ambient
uv run --locked --no-sync python -m pytest -q tests/test_guard_ambient.py
```

## Packaging

Both wheel installations matched the corresponding Git revisions for
all 85 packaged Python and text files, including the ERFA notice.
The source distribution verifier checked 162 files on each build.
The wheels contained the same release extension, SHA-256
`1a849e464b8f55a038d6ed1655db7c3f7cf38f8a0f346afe99062bb58dd8f718`.

| Build | SHA-256 |
|---|---|
| Fixed, CPython 3.12 Linux wheel | `7d1b7b1bca1a207db071997dd6bf3a0f71bb613d16568fb09bcf50c97b7bd500` |
| Fixed, source distribution | `2647271bccd5cabd605c7fb415dcbd246dcbe0fe1089c0b6cd581b3fcc2bcd41` |
| Extended, CPython 3.12 Linux wheel | `4ce449a7034b95bfc09d0c0c20975292a81c06d431ace23e86d5d854fe95be27` |
| Extended, source distribution | `4f68111c8370a1734b8615bbc3622c1b88f748d14447ac2d5f109236bc4affb4` |

An independent uv project installed the [public timing revision](https://github.com/BowangLan/rastropy/commit/c210324a5c313f3b295d3c56793ed2092a7882d6)
with a pinned Git URL. Both [coordinate examples](../../coordinates.md#repeated-observation-times)
matched Astropy and reported the intended native paths. A second clean
project installed the [extended public revision](https://github.com/BowangLan/rastropy/commit/e9316fd12ce08c3349043386485eaa89f405a1bd)
and reproduced those checks plus an EarthLocation observation with
time-varying GCRS position and velocity. These are local
build identities. No binary distribution is required to install from Git.

## Recheck

Use the [locked setup](METHOD.md#reproduce-with-uv). The optional
[ground-site command](PROOF.md#ground-based-observing) uses Astroplan.
The catalog audit reads the published records without downloading data.

```sh
uv run --locked --no-sync python -m pytest -q \
  tests/test_apparent.py tests/test_apparent_benchmark.py \
  tests/test_gcrs_catalog.py tests/test_observing.py \
  tests/test_observing_benchmark.py tests/test_native_buffers.py
uv run --locked --no-sync python -m benchmarks.gcrs_catalog audit \
  --output docs/benchmarks/development263/raw/cells.jsonl
mkdir -p benchmark-results/upstream263
for suite in astroplan astropy; do
  for mode in stock scope; do
    uv run --locked --no-sync --with numpy==2.5.5 --with astroplan==0.10.1 \
      --with matplotlib==3.10.9 python docs/benchmarks/development262/upstream.py \
      "$suite" "$mode" "benchmark-results/upstream263/$suite-$mode.json"
  done
done
```
