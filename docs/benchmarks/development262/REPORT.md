# Solar positions and observing schedules

[All measured intervals](METRICS.md) · [Interactive comparison](results.html) ·
[Machine-readable summary](summary.json) · [Worker records](raw/) ·
[Reproduction](METHOD.md) · [Compatibility tests](CHECKS.md) · [Proof obligations](PROOF.md)

## End-to-end NEOWISE separation

For a source detection, how far is its apparent direction from the Sun at
the recorded time? The calculation reads a local Parquet file, builds
Astropy times and coordinates, evaluates the Sun, transforms source
directions into GCRS and computes all angular separations in file order.
Each input passes a parity check before timing. All 125 measured and
gate workers for the surveys also passed the per-worker output checks.

| Detections | Times | Stock A | Stock B | Scope | Direct | A / Scope | A / Direct |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 8,192 | 32 | 1.260 s | 1.407 s | 31.5 ms | 36.0 ms | 40.03× | 34.97× |
| 65,536 | 101 | 10.273 s | 10.110 s | 131.3 ms | 120.4 ms | 78.23× | 85.30× |
| 732,246 | 309 | 123.405 s | 122.725 s | 2.047 s | 2.097 s | 60.27× | 58.85× |

**None cleared the 100× screen.** These are diagnostic medians of eight
balanced rounds per size. The 95% A/B intervals exceeded the allowed
0.95 to 1.05 range at every size. For the largest sample the stock
control interval was 0.927 to 1.065. The intervals for the two full-task
ratios were 47.35× to 69.09× and 50.62× to 66.35×. Neither method won at
every size. Peak process RSS for the largest sample was 558 MiB for stock A,
538 MiB for Scope and 547 MiB for Direct.

**Scope** keeps the original imports. **Direct** uses the local solar
function before opening the observing scope for the frame transformation.
Both use the existing time scale accelerator. On the largest input,
`get_sun` itself took 69.08 s for stock A versus 91.3 ms for Direct,
a 757× point estimate. The stock interval for this stage also missed
the limit. The rest of the calculation still works on each individual
direction, and the direct approach evaluates a compact ephemeris again
for the frame transform. The full-task speedup is much smaller.

A separate Fermi control with 8,192 distinct observation times returned
the same positions with no row reuse. The observed ratio was 0.97×,
with an interval spanning one. This path can add overhead.

## Separate ephemeris table

The [60-round follow-up](EPHEMERIS.md#results) used a second catalog
partition. Reading 65,536 timestamps and constructing a solar ephemeris
table took 23.48 ms with the direct path and 6.23 s and 6.16 s with stock.
The two measured ratios exceeded 260×. The stock interval reached 1.058
against a 1.05 limit, so the result remains diagnostic. This table
omits source directions and their transformation to GCRS.

## Observing plans

With [Astroplan](https://astroplan.readthedocs.io/en/stable/tutorials/scheduling.html),
the original recipe encounters the same undefined name at line 322 in
both implementations. After two documented variable-name repairs, all
ten scheduler returns, 1,808 constraint evaluations, nine score arrays,
526 cached entries and eight sets of plotted curves matched in each
comparison. Target iteration can change plot color assignments between
stock processes. [Both replay series](scheduling.json) retain the raw
raster hashes and order-conditioned comparisons. The recipe remains
outside any successful speed vote.

## Audit the published records

Use the locked environment from the [method](METHOD.md). These checks
need no source data downloads. Node is used only for the last command.

```sh
study=docs/benchmarks/development262
PYTHONPATH="$PWD" uv run --locked --no-sync python "$study/publish.py" --check
PYTHONPATH="$PWD" uv run --locked --no-sync python "$study/compare_schedules.py"
node "$study/check_chart.mjs"
```

These measurements cover an AMD EPYC KVM guest, a pinned CPU, CPython
3.12.16, Astropy 7.2.4, NumPy 2.5.5 and PyERFA 2.0.1.5. A single catalog
part and one photon sample cannot establish population-level speed,
workflow frequency or general behavioral equivalence.
