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

## Checks after adding dispatch counters

The [new 64-model run](audited-medium.json) used twelve rounds on the
same seeded grid. The unit audit recorded one Astropy search and 63 cache
hits, with exact output parity for the scope and local import. Its median
ratio was 11.75× with a bootstrap interval of 10.86–15.69×. The stock
control ratio of 0.921 again failed the 5% screen. The medium result remains
**inconclusive**. The [interactive view](../results.html) displays the
original eight-round experiment.

The [17,940-model super check](super-verified.json) used a 2,700 MiB
budget after the earlier jobs had finished. The first increased-budget
process terminated with signal 15 and produced no report. A fresh,
journaled execution verified the five float64 columns at zero tolerance
on **both** the scoped and local-import paths. It recorded one search and
17,939 hits. It performed no timing rounds. The [coordinator](grid-events/cosmology_proposals/super/events.jsonl)
and [worker](grid-events/cosmology_proposals/super/timing/events.jsonl)
logs preserve the completion sequence. Their file references are relative
to this directory. Original installation paths are omitted from the
report as above.

```bash
uv run --locked --no-sync python -m benchmarks.run --cases cosmology_proposals \
    --tier super --seed 41 --gate-only --repeats 1 --allow-expensive \
    --timeout 1800 --max-memory-mib 2700 --events-dir benchmark-results/proposals-events \
    --output benchmark-results/super-proposals.json
```

The later records have the same 212-file source identity as each other.
Their wheel SHA-256 is
`b2f63449cbc7c429ca2b0c14c7d7cbcdee5ccf0035dbf1d7b57128b6713f3a8d`.
The super run began with the offline report files still uncommitted.
The source digests were checked against the Git revisions recorded
in the publication fields.
