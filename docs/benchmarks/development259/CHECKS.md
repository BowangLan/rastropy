# Verification record for stable index construction

The [measured implementation](https://github.com/BowangLan/rastropy/commit/fac1872adf3f24567311c4a13a237ae392b7dc9f)
used CPython 3.12.16, NumPy 2.5.5, Astropy 7.2.4 and PyArrow 23.0.0 on
Linux x86-64. The public measurements use the installed release wheel.
Both candidate roles used the same extension. The follow-up adds a
runner and tests without changing the measured package.

| Check | Result |
|---|---|
| Rust with the locked dependencies | 238 tests passed, Clippy clean with warnings denied |
| Exact local native binary and libm qualification for statistics | 982 passed with six warnings on nonfinite inputs |
| Initial targeted installed-wheel suite | 1,227 passed |
| [Sorter and composition tests](../../../tests/test_column_sort.py) and [both benchmark audits](../../../tests/test_index_order_benchmark.py) | 227 passed including both table classes and both order directions |
| Installed-wheel full suite with Lightkurve | 21,633 passed, 1 failed, 2 skipped, 389 passing subtests |
| CCDProc 2.5.1 optional tests | 378 passed |
| Fresh check of `tests/test_guard_ambient.py` alone | 19 passed |
| [Public API comparisons](../../../checks/public_api/README.md) on an independent [Git installation](https://github.com/BowangLan/rastropy/commit/93cda46eda7080993b6dd9afc3f9a2859c73ecd8) | 256 comparisons and 11 coverage checks passed with Matplotlib and pandas |
| [Astropy table tests](upstream.json) with and without the sorter | 1,728 passed, 14 expected failures and one skip per role, matching event digests |
| [CI for the measured implementation](https://github.com/BowangLan/rastropy/actions/runs/49325175036) | Green on 3.11, 3.12 and 3.13. The 3.12 main suite recorded 20,616 passes and 992 skips. |
| Source archive | 153 source files verified |

These are overlapping checks. The portable jobs exclude some runtime-specific
tests. CI and local wheel tests may admit different native paths. A successful
run cannot settle [the earlier x87 metadata discrepancy](../development258/CHECKS.md)
in the separate time-series guard.

## Unresolved local failure

The full run failed in the `default` case of
[the read-only time-series guard check](../../../tests/test_guard_ambient.py#L98).
The first reported difference was byte 22 of the 46-byte environment
and errno key. The expected value was `0x10` and the observed value
was zero. The check exercises binning admission, with no table sorting
or catalog selection. The two skips were the CCDProc modules run
separately. The isolated guard pass does not cancel the failure.

The [diagnostic](ambient.py) on the same installed wheel rotates four
conditions, restores a nonzero x87 state, then compares all bytes of
the captures before and after each condition. It also reads the
thread's voluntary and involuntary switch counters outside each pair.
It records every trial including unexpected initial states. The
[counts](ambient.json) contain offsets only, without process addresses.

| Condition | Trials | Initial mismatches | Changed after | Changed with no counted switch |
|---|---:|---:|---:|---:|
| Immediate recapture | 4,096 | 0 | 1 | 1 |
| Python loop without guard | 4,096 | 2 | 246 | 246 |
| Default guard | 4,096 | 0 | 22 | 22 |
| `time.sleep(0)` without guard | 4,096 | 0 | 1,553 | 9 |

All changes between captures were at offsets 22–26 and 28–33. Some
occurred with no guard and no counted thread switch. Guest thread
counters cannot identify all interruptions. The observation windows
have different durations and the original failed comparison had no
switch instrumentation. These counts cannot identify its cause or
establish that the guard preserves state. No acceptance rule changed.
To repeat on the supported Linux ABI, use an available CPU in place
of CPU 1 if needed. The counts can vary.

```sh
taskset -c 1 uv run --locked --no-sync python docs/benchmarks/development259/ambient.py
```

## Editing a reordered table

The first version of the mutation test assumed an index on the reordered
table referred to that table's ID Column. All four stock cases disproved
this. With 4,128 selected visits, repeated requests, ties and NaNs, the
index retained the **pre-permutation** ID Column. The original Astropy
7.2.4 and scoped paths both failed an edit to row 0 with `ValueError`
and the message `Could not remove row 0 from index`. A subsequent
`remove_indices("id")` also raised `ValueError`. This is specific to
the tested operation sequence. Do not assume arbitrary indexed gathers
remain editable.

The regression test compares actual key references, sharing, the stored
index, warnings, failures and the resulting state. In the same example
an independent copy without indices and a fresh index supported the edit,
row deletion and subsequent lookup. For the [README](../../../README.md)
example use the following sequence before making changes.

```python
with ordered.index_mode("discard_on_copy"):
    editable = ordered.copy()
editable.add_index("objectid")
```

## Local artifact identity

| File | SHA-256 |
|---|---|
| `rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl` | `dba94634a7345536c9d8d84c50ef787f203582027de1da2a6c9f66a015a3e097` |
| `rastropy-0.13.0.tar.gz` | `961326efa729ded92143749c930a7e92011be09cdae1b76d69db7e2a043fe789` |
| Installed `_native` | `37942685ec21749da9dcdb84f9a63cdbfeb4176371cb3f33ebfb906e36dc5641` |

These hashes identify a particular local build. Rebuilding with another
compiler or environment can produce different bytes. The public Git
repository provides source, measurements and verification programs.

## Reproduction

Use the [locked setup](METHOD.md). Run the upstream roles in fresh
processes. Each writes its own outcomes and does not require network access.

```sh
study=docs/benchmarks/development259
export PYO3_PYTHON="$PWD/.venv/bin/python"
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
uv run --locked --no-sync python -m pytest -q tests
uv run --locked --no-sync python -m pytest -q tests/test_column_sort.py tests/test_index_order_benchmark.py
uv run --locked --no-sync python "$study/upstream.py" A stock.json
uv run --locked --no-sync python "$study/upstream.py" C scoped.json
cmp stock.json scoped.json
```

The optional [upper boundary test](limits.py) needs at least 2 GiB
of free memory. It compares all positions with Astropy and an independent
integer formula for alternating runs. The four cases check run expansion at
31,999,999 rows, dense partitioning and all-equal keys at 32,000,000 and
delegation at 32,000,001. A direct native call at the last size also
declined without writing to either buffer.

```sh
uv run --locked --no-sync python "$study/limits.py" | cmp - "$study/limits.json"
```
