# Observing checks

The release wheel contained native SHA-256
`746f2f0af602b6d0c3723742a72b27fee624b4755fb9c862b3bcbb07fe42b77e`.
The separate release build matched the local extension byte for byte.
The source distribution verifier compared 160 source files. The statistical
path tied to a qualified binary was retested on that binary before its
identity was added to the allowlist.

The first installed-wheel run collected the old import and native buffer
inventories. It finished with 22,209 passes, two skips and two failures.
The same inventory failures appeared in [CI](https://github.com/BowangLan/rastropy/actions/runs/49386816633).
After adding `get_sun` and four `epoch_rows` buffers to those checks,
both affected files passed locally (255 tests), and the [corrected CI run](https://github.com/BowangLan/rastropy/actions/runs/49388444751)
passed on CPython 3.11, 3.12 and 3.13. The extra CCDProc run below
covered the two deferred modules. A fresh consumer installed the public
[benchmark revision](https://github.com/BowangLan/rastropy/commit/a224b088a1653c82eab071c28a87c35e1084342c)
via `uv add` with the Git revision pinned. The example reached both
scoped routes and direct solar evaluation, matching Astropy Cartesian values.

| Check | Outcome |
|---|---|
| Rust unit tests | 249 passed including the new [date indexing cases](../../../rust/src/epoch_rows.rs) |
| Numerical qualification | 982 passed with six warnings |
| [Focused comparisons](../../../tests/test_observing.py) | 142 passed, including leap seconds at two sites, import order and eviction |
| [Benchmark tests](../../../tests/test_observing_benchmark.py) | 21 passed, including record corruption, control instability and order balance |
| Additional CCDProc tests | 378 passed |
| Public API survey | 13 controls and 520 comparisons passed, unchanged dispatch report |
| [Astroplan stock](raw/astroplan-stock.json) and [observing](raw/astroplan-scope.json) | All 86 tests in its seven core test files passed in each process, six warnings per run |
| [Astropy stock](raw/astropy-stock.json) and [observing](raw/astropy-scope.json) | Six coordinate test files gave 137 passes, three skips, one expected failure and 30 deselections per process, 14 warnings |
| [Scheduling comparison](scheduling.json) | Both runs matched the line 322 failure and all 84 adapted steps across both stock processes and the candidate |

The [upstream probe](upstream.py) runs pytest with the supplied offline
Astroplan name and site mocks, IERS automatic download disabled and remote
tests deselected. Each suite produced the same ordered test IDs, phases,
outcomes and expected-failure flags between stock and scoped runs. Pytest
reports the expected failure as a skipped call with a separate flag.
Both scoped runs dispatched all three ERFA wrappers to Rust. Warning
counts alone do not establish message-level parity in these upstream suites.

The tutorial used two different installations of Astroplan 0.10.1 and
Matplotlib 3.10.9. The first is [archived separately](initial/README.md).
The second matched the documented uv command. In the latter adapted run
only one of eight raster pairs agreed between the stock processes. Five
candidate rasters agreed directly with stock A and seven agreed with A or B.
Across both runs every candidate raster has a matching stock example at the
same plot position with the same target order. The same-order comparisons
cover 16 observed position/order combinations across the eight figures.
This conditional match does not guarantee reproducible colors in arbitrary
fresh processes. The scientific curve hashes match independently of order.

Use a fresh output directory for the upstream tests. To check the stored
tutorial evidence from the repository root use the last two commands.

```sh
study=docs/benchmarks/development262
mkdir -p benchmark-results/upstream262
for suite in astroplan astropy; do
  for mode in stock scope; do
    uv run --locked --no-sync --with numpy==2.5.5 --with astroplan==0.10.1 \
      --with matplotlib==3.10.9 python "$study/upstream.py" "$suite" "$mode" \
      "benchmark-results/upstream262/$suite-$mode.json"
  done
done
PYTHONPATH="$PWD" uv run --locked --no-sync python "$study/compare_schedules.py" \
  > benchmark-results/scheduling262.json
cmp "$study/scheduling.json" benchmark-results/scheduling262.json
```

See the [method](METHOD.md) and the [argument for row reconstruction](PROOF.md).
