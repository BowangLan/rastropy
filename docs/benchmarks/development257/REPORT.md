# Datetimes from NEOWISE and Fermi timestamps

All 180 worker records matched the stock output checks. **Zero of nine
file-to-object comparisons qualified for the 100× target.** UTC-aware
exports had large observed speedups, but none of the stock-control intervals
stayed within the preset 5% band. Treat these ratios as observations
on one shared Linux machine.

| Largest case | Rows | Astropy A | Astropy B | Rastropy | Median A/C | A/B 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| UTC-aware datetime | 65,536 | 23.014 s | 22.550 s | 37.745 ms | 609.72× | 0.85–1.09 |
| Naive datetime | 732,246 | 3.833 s | 3.938 s | 372.369 ms | 10.29× | 0.82–1.14 |
| Photon intervals | 1,048,576 | 34.122 s | 34.733 s | 478.786 ms | 71.27× | 0.93–1.04 |

The aware path saves a per-element Astropy TimezoneInfo construction.
The naive path has no such work to remove. Both use ERFA for the calendar
fields. For Fermi the isolated duration export measured 256.80× on the
largest input. Including file access and constructing the TimeDelta array
reduced the observed ratio to 71.27×. Adding the conversion back from Python
objects reduced it to 60.44×. Peak worker RSS on the largest Fermi trial
was 311.1 MiB for stock and 316.8 MiB for the candidate.

[All timings and intervals](METRICS.md) · [Interactive chart](results.html)
· [Method and data](METHOD.md) · [Proof scope](PROOF.md)
· [Raw worker journal](raw/clocks.jsonl) · [Summary](summary.json)

## Interpretation

The nine cells are three task definitions at three sizes, with the same
input files reused at multiple sizes. They have no project votes.
The [source survey](../development229/SURVEY.md) motivates profiling,
and does not estimate runtime shares. Neither the data nor these timings
establish the target of 100× across 90% of workflows.

The coordinator launched one pinned benchmark process at a time, with
one thread requested per numerical runtime. The host was shared. Some
correctness checks ran on another core. Shared resources, clock changes,
interpreter startup conditions and scheduler activity can affect times.
Worker peak RSS includes the warm-up and verification. A fresh process
does not give a cold file cache. The control intervals reflect only six
paired rounds on one machine. No failed measurements were replaced.

## Reproduction and integrity

The library was built from [ddb60e4](https://github.com/BowangLan/rastropy/commit/ddb60e468d332a47ec1c4cdba5aacb8405d13368).
The [measurement harness](https://github.com/BowangLan/rastropy/commit/23b2c84943804700cb5963c5bca3495c2959a258)
used the installed wheel on core 1. The release extension matched the
locally tested binary byte for byte. The [checksums](SHA256SUMS) protect
the recording against accidental changes. Git history identifies the
specific public artifacts. A locally rebuilt binary may differ.

| Measured build | SHA-256 |
|---|---|
| Release wheel | `56f79dde44780e09b2e44e26c43ff72213ac9f192517af4ac8a2c78b3470d9c3` |
| Native extension | `0b45039b82d73a4a5bd30b938a40dc5fe4962bb07c7d6ed252a0d271f736109d` |
| Source distribution | `ae94e34c7603c57224de41b8cf04eae18379bc84f4afea2049cd37833ce1504e` |

Run the following from the repository root with the locked dependencies.
The offline journal audit uses neither the original binary nor survey files.
Node checks the four chart controls and all 36 plotted intervals.

```sh
dir=docs/benchmarks/development257
sha256sum --check "$dir/SHA256SUMS"
uv run --locked --no-sync python "$dir/publish.py" --check
node "$dir/check_chart.mjs"
uv run --locked --no-sync python -m pytest -q tests/test_time_objects*.py tests/test_native_buffers.py
```

[stress.py](stress.py) exercised 196,608 signed duration exports at or
either side of candidate half-microsecond inputs, 65,536 timezone-aware
outputs and 65,536 inputs for each Python type. All four routes had to
dispatch. The [stress record](raw/stress.json) binds the Julian parts
and duration tuples. To replay the independent oracle suites and these
probes on the locked 3.12 profile, run the following commands.

```sh
dir=docs/benchmarks/development257
mkdir -p benchmark-results
uv run --locked --no-sync python "$dir/stress.py" > benchmark-results/stress257.json
cmp benchmark-results/stress257.json "$dir/raw/stress.json"
for role in A C
do
  uv run --locked --no-sync python "$dir/upstream.py" "$role" "benchmark-results/upstream-$role.json"
  cmp "benchmark-results/upstream-$role.json" "$dir/raw/upstream-$role.json"
done
```
