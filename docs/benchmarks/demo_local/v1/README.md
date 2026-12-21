# What prompted the change to short-call timing?

The first [local comparison](../README.md) ran on 18 wheel installations.
All returned the local Astropy answers. **None of the 18 Bayesian
Blocks speed ratios qualified** on either CPU or elapsed time. The
independent repeats varied too much. We keep those measurements here.

[Open the saved chart locally](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local/compare.html)
for the Astropy 7.2.4, Python 3.12, Linux x86-64 job. Inspect
[all clocks and controls](results.csv) or follow the
[build records and SHA-256 digests](records.json).

## When did the result depend on the previous call?

In 17 of 18 installations the median Rust time per Blocks call was
longer immediately after an Astropy visit than after another Rust
visit. On the illustrated installation those medians were 299 and
232 microseconds. We compared adjacent timed visits, including across
round boundaries, leaving out the first visit. Each visit had two
calls. We chose this diagnostic after seeing unstable repeats.
The association does not identify a cause.

The original design used the same two four-row Williams squares for
both methods. Each library had a primary and a repeat. This balanced
preceding calls *across* rounds. Individual rounds could give the two
Rust visits very different predecessors. We resampled whole rounds,
so those differences affected the repeat intervals. The [revised
schedule](../METHOD.md) keeps these data separate.

## Period search around a known eclipse

The eclipse check used 8,193 periods. Every installation agreed with
its local reference. The twelve Linux jobs passed the stability checks.
The six Apple Silicon jobs did not. The table shows median paired CPU
speedups for one fixed method, `BoxLeastSquares.power` with equal
weights and likelihood. The runners can differ even for the same
platform. Avoid interpreting differences between rows as version effects.

| Astropy | Python | Linux x86-64 | Linux ARM64 | Apple Silicon |
|---|---|---:|---:|---:|
| 7.2.4 | 3.11 | 10.52× | 4.69× | Withheld |
| 7.2.4 | 3.12 | 16.21× | 4.67× | Withheld |
| 7.2.4 | 3.13 | 11.19× | 4.69× | Withheld |
| 8.0.3 | 3.11 | 14.96× | 4.70× | Withheld |
| 8.0.3 | 3.12 | 11.34× | 4.68× | Withheld |
| 8.0.3 | 3.13 | 14.50× | 4.70× | Withheld |

The [x86-64 run](v7-x86312/demo.json) with Astropy 7.2.4 and Python
3.12 measured 351.43 ms for Astropy and 21.67 ms for Rastropy. The
95% bootstrap interval for the paired ratio was 16.09–16.33.
The focused search centers on the published period. See [the full
grids](../../weighted_bls/README.md) for a different question about
matching published periods without using the label to set the center.

## Across CPU families

All builds agreed on 33 block boundaries, the same periodogram
maximum and the same 11 observations inside that eclipse. The hashes
of seven of eight periodogram arrays were identical across all builds.
The `transit_time` hashes differed between x86-64 and ARM64.

Using the independently [reconstructed fused multiply-add](../../release_replay/rounding.py)
for the box centers reproduced the ARM64 array hash. It changed
1,450 times by at most 6.94 × 10⁻¹⁸ day and flipped zero of the
1,300,650 membership decisions at those trials.
[Exact counts](rounding.json) · [A different weighted grid where the mask changes](../../doctor_check/PHASE.md)

## Verification

- [Full builds](https://github.com/BowangLan/rastropy/actions/runs/50804782082)
  and [time-series builds](https://github.com/BowangLan/rastropy/actions/runs/50804803513)
  at [the same revision](https://github.com/BowangLan/rastropy/tree/6a207f79b7d69c9dd185b0fc35d82f7cb22cb8d5)
  used CPython 3.11–3.13. All jobs ran the installed command and then checked
  the saved files. No public wheel release was made from this run.
- We verified the downloads of all 18 build artifacts, including the archive,
  wheel, extension, probe and demo digests. We compared wheel contents,
  RECORD and sources with the two source distributions. The extra Astropy
  8 records check the separate time-series build.
- In a [locked Linux x86-64 checkout](../../../../README.md#install-with-uv),
  the commands below verify the stored reports and recalculate the answers,
  both clocks, controls and chart. They do not require the original binary
  downloads. The clocks describe those jobs and cannot be replayed.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.demo_local.results --check
uv run --locked --no-sync python -m pytest -q tests/test_demo_local_records.py
```

To repeat the extra binary check while the build artifacts are
available, save each unmodified Actions ZIP in `archives/<key>.zip`
where `<key>` is the corresponding directory name here. Save the
matching build metadata from `records.json` as `<key>.json` next to
`archives/`. Pass this parent directory and the two extracted source
trees at the recorded revision to
[`catalog.prepare`](../catalog.py) as `prepare(ORIGINAL, parent,
{7: full_tree, 8: timeseries_tree}, check=True)` using `pathlib.Path`
objects. This reads each ZIP without importing the foreign extension.
