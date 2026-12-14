# Indexed lookup on ZTF DR24

**No complete task qualified for 100×.** Across six task and size
combinations the median speedup from warm Parquet files to selected
Astropy tables ranged from 1.76× to 11.28×. All 120 workers agreed with
the stock output checks. None of the six 95% intervals comparing the two
stock runs stayed inside the preset 5% band. Treat the speedups as
observations on one shared machine.

| Task | Input rows | Returned rows | Astropy A | Scoped lookup | Median speedup | Paired 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| Catalog | 65,536 | 4,096 | 256 ms | 25.9 ms | 9.90× | 7.85–12.93× |
| Catalog | 899,259 | 65,536 | 3.74 s | 332 ms | 11.28× | 8.11–12.91× |
| Catalog | 4,339,839 | 262,144 | 16.68 s | 2.15 s | 7.77× | 5.86–9.66× |
| Visits | 144,957 | 77,036 | 336 ms | 72.0 ms | 4.66× | 3.76–5.28× |
| Visits | 1,803,118 | 303,542 | 1.54 s | 517 ms | 2.98× | 1.46–3.48× |
| Visits | 18,700,759 | 1,364,819 | 8.94 s | 5.09 s | 1.76× | 1.56–1.92× |

## Where the time goes

The catalog case selects unique sources. On the medium resident index,
looking up 4,096 IDs took a median 232.0 ms with Astropy and 1.425 ms
with the lookup scope, a ratio of 162.84×. The stock-control interval
was 0.99–1.38. Adding selection and index relabeling reduced the ratio
to 48.16×. Including file access and construction reduced it to 9.90×.

In the largest visits case, 65,536 targets expanded to 1,364,819 visits.
The scoped median was 404 ms for positions, 1.06 s through row gathering,
and 5.09 s including file access, flattening and indexing. The corresponding
ratios were 10.26×, 4.52× and 1.76×. The peak worker RSS including validation
was 1,082 MiB for the scoped path and 1,078 MiB for stock A.

A specialized all-hit NumPy search was competitive. On the largest visits
index it took 219 ms in candidate workers, faster than the 404 ms public
lookup. On the largest catalog the public lookup took 197 ms and the NumPy
comparison took 255 ms. NumPy was timed second in every process on the
already accessed index. It uses internal arrays without general eligibility
or fallback behavior. These comparisons suggest separate opportunities in
index construction, repeated matches and gathering output columns.

## What was checked

Both stock roles use original Astropy 7.2.4. C enables the lookup context
on the original class. Each cell has two correctness workers followed by
six balanced rounds of three fresh processes. The runner validates both
the requested order and all gathered values, table and index storage
digests, position lists, and the separate NumPy search. No retries or
excluded workers were needed. Use the [measurement protocol](METHOD.md)
for limits, file sources and sampling. The [downstream check](PROOF.md)
uses actual Gammapy code on the H.E.S.S. observation index. Neither it nor
the controlled ZTF scenarios is a whole-project vote in the
[public-code survey](../development229/SURVEY.md).

Read the [test results and unresolved x87 mismatch](CHECKS.md), including
one failure in an unrelated time-series guard on the installed wheel.
The [integer search argument](PROOF.md#conditional-equivalence) is conditional.
The observed results cannot establish parity for arbitrary Python state.

## Audit without downloading the survey

See [all timings, intervals and controls](METRICS.md), the
[interactive chart](results.html), [summary](summary.json) and
[120 raw records](raw/lookup.jsonl). Run these commands from this revision
of the repository with the locked environment. Node checks all three chart
views. The final command checks source, evidence and generated outputs.

```sh
study=docs/benchmarks/development258
uv run --locked --no-sync python -m benchmarks.index_lookup audit --tiers medium large super --output "$study/raw/lookup.jsonl"
uv run --locked --no-sync python "$study/publish.py" --check
node "$study/check_chart.mjs"
sha256sum --quiet -c "$study/SHA256SUMS"
```
