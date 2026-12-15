# Model proposal measurements

These are [synthetic parameter grids](../../../benchmarks.md#cosmology-proposals).
The [full adapted lensing replay](../lensing/README.md) includes the sampler,
KDE and graphics. The grid isolates the cost of constructing the models
and computing their density, dark energy fraction and angular distances.

| Case | Rounds | Stock repeat ratio | Scoped ratio | Bootstrap 95% interval | Verdict |
|---|---:|---:|---:|---:|---|
| [64 models](proposals.json) | 8 | 1.186 | 15.03× | 12.60–19.09× | Inconclusive |
| [1,024 models](proposals-large.json) | 7 | 0.979 | 13.15× | 10.75–14.66× | Faster |

Both scoped and local-import controls passed exact byte checks. The
first medium run failed the 5% stock repeat screen. Timing order was
randomized with seed 41, using the default warmup, single-thread settings
and one pinned logical CPU. Other processes shared the host. Intervals
quantify sampling variation in the observed rounds. The stability screen
cannot account for every source of systematic drift.

The [initial super request](guarded.json) stopped at the default 2,048 MiB
budget. Its estimated 2,642 MiB exceeded that limit. The skipped run has
no time or parity outcome.

These records preserve the original working-tree flag and base revision.
All 212 measured source digests match [the committed benchmark](https://github.com/BowangLan/rastropy/commit/dc78c76e06af40bb4c6f0250d48c39952b7ca583).
The grid asserts the scope's search, reuse and restoration counts inside
each call. In these early reports the general dispatch counter was empty,
so the runner marked the backend as forwarded to Astropy. The
[reporting update](https://github.com/BowangLan/rastropy/commit/358c8360e2949a8fef3b97cc05e22eff7edafe67)
records reuse separately. The optimization reuses a Python unit conversion.
It makes no claim for a new native kernel.

The public JSON copies omit local installation paths. Each includes
the original file digest, source verification revision, individual
timings where available and recorded quality decision. The runtime
digest in the original report covers the omitted paths.
