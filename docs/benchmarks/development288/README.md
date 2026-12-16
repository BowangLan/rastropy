# Fermi LAT flags in binary FITS tables

The [example](../../../examples/fermi_flags.py) applies SOURCE and FRONT
flag cuts to a public week of gamma-ray events, preserves their order
and writes six FITS columns. It is a diagnostic export. For science,
use the full mission product, quality cuts and exposure model.
[Try the script](../../fits-bits.md) with or without the Rust converters.

## Findings

* **Selection and export** took 349 ms with Rastropy and 1,851 ms with
  Astropy for all 3,776,789 input events. The paired median gain was
  5.290× with a 95% interval of 5.268–5.352×. The 100,000 and 1,000,000
  row versions reached 2.016× and 4.433×. Each also passed the comparison
  with the previous build, which already accelerates FITS headers.
* **Reading all 23 columns** was 1.629× and 10.973× faster at the two
  smaller sizes. The full-week read had an observed ratio of 12.476×.
  Its two stock runs had a paired interval of 0.946–1.034×, outside the
  required 0.95–1.05× range. This comparison is inconclusive against
  both baselines. No samples were removed.
* **Output equality** held across 312 operations including warmups.
  The largest selection contained 1,902,893 rows. Its full file SHA-256
  was `11f806211b774749bcd5986007cc481a29f369ff1457865645c5b22f7c5f6f6b`.
  The [raw reference](reference.json) also checks the six fields and
  packed rows independently of both FITS converters.
* **Limits** include separate machines per size, warm local files,
  memory mapping and one CPU per job. Compare within each size.
  Peak memory included setup and validation. The largest run reached
  829 MiB in the current worker. The overlapping samples and nested
  stages add no votes to the [ten-project panel](../../workflow-notes/README.md).
  No complete operation reached 100× here.

See [times, controls, intervals and memory](REPORT.md),
[interactive results](results.html), [method](METHOD.md) and
[proof obligations and empirical coverage](PROOF.md).

## Records

The [measured revision](https://github.com/BowangLan/rastropy/commit/f6fe18989bb9341e03ca7360e36fb4ee7ca2fa00)
contains the method, harness and implementation. The comparison used
[0285519](https://github.com/BowangLan/rastropy/commit/0285519b5946b81b3dd98f902dba5591952b77d8).
These are all jobs in the public measurement run.

| Size | Paired rounds | Job | Record |
|---|---:|---|---|
| Medium | 16 | [153643818956](https://github.com/BowangLan/rastropy/actions/runs/49860536507/job/153643818956) | [medium.json](medium.json) |
| Large | 12 | [153643819593](https://github.com/BowangLan/rastropy/actions/runs/49860536507/job/153643819593) | [large.json](large.json) |
| Super | 8 | [153643819622](https://github.com/BowangLan/rastropy/actions/runs/49860536507/job/153643819622) | [super.json](super.json) |

A development profile identified bit expansion as the dominant cost
of reading this file. A first draft requiring 256 rows missed all
43 bit conversions in the upstream tests. Exploratory small arrays
suggested useful gains for wider fields and overhead for single bits.
The published guard allows small tables with at least eight bits per
field. It makes no speed guarantee for any particular input.

A local medium rehearsal before commit used a development extension
with the previous revision still recorded as HEAD. Both complete
operations also had unstable controls. The stock intervals were
0.983–1.353× for reading and 1.019–1.600× for export. This rehearsal
is excluded from the public wheel comparison. The verifier rejects
a candidate reporting the previous revision.

## Verify from the repository root

These checks need no mission download. The solver models individual
bit and layout properties. The verifier checks the pinned records,
round schedules, dispatch, output hashes and 24 deliberate corruptions.
The Node test also checks the displayed ratios and interval markers.

```sh
study=docs/benchmarks/development288
uv sync --locked --python 3.12.16 --extra parquet --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --locked --no-sync python -m pytest -q tests/test_fits_bits.py tests/test_fermi_flags.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked fits_bits
```

Use a machine with at least 1 GiB free for the boundary checks. Upstream
outcome hashes can depend on the installed pytest plugins and optional
dependencies. The recorded comparison used the locked test environment.

```sh
uv run --locked --no-sync python -B "$study/limits.py" | cmp - "$study/limits.json"
checks=$(mktemp -d)
for arm in stock scoped; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$checks/$arm.json"
    cmp "$checks/$arm.json" "$study/$arm.json"
    uv run --locked --no-sync --with objgraph==3.6.2 python -B "$study/upstream.py" "$arm" "$checks/objgraph-$arm.json"
    cmp "$checks/objgraph-$arm.json" "$study/objgraph-$arm.json"
done
```

On a separate large-memory Linux host, run the two variable-length
heap tests with `--heap-only`. They allocate several GiB and write
a file larger than 2 GiB. The CI job uses the following commands.

```sh
for arm in stock scoped; do
    uv run --locked --no-sync python -B "$study/upstream.py" --heap-only "$arm" "$checks/heap-$arm.json"
done
cmp "$checks/heap-stock.json" "$checks/heap-scoped.json"
```

## Remeasure

Use a separate full checkout with Git history on Linux. The launcher
syncs its environment without installing the working project and builds
both wheels into an empty run directory. The [protocol](METHOD.md)
describes the input download and optional `FERMI_FILE` reuse.
Fresh records may have different timings and decisions. The report
validates the local sources and requires compatible dependency versions,
the pinned weekly input and the same output bytes.

```sh
study=docs/benchmarks/development288
out=$(mktemp -d)
bash "$study/measure.sh" "$out" medium large super
PYTHONPATH="$PWD" .venv/bin/python -B "$study/report.py" --fresh "$out"
```
