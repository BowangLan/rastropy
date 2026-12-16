# Kepler-69 and ZTF transit searches

The full offline [Lightkurve analysis](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
took a median 41.15 seconds with Astropy and 22.40 seconds with
Rastropy. The paired speedup was **1.834×**. Both search cells
together ran 5.707× faster. Even removing those cells entirely from
the stock run would yield only 2.13× if other costs stayed fixed.
This limit applies to the instrumented offline notebook.

[Measurements](REPORT.md) · [Interactive comparison](results.html) ·
[Protocol](METHOD.md) · [Parity argument](PROOF.md) ·
[Public run](https://github.com/BowangLan/rastropy/actions/runs/49694283986/job/153075512640)

## What changed

The [Rust kernel](../../../rust/src/bls.rs) folds dense observations in
blocks of eight and adds them in input order. On sparse grids it skips
a pair of prefixes only if a rounded score bound excludes a winner or
tie, or if no duration fits. The [assumptions](PROOF.md) distinguish
the solver checks from the floating-point argument. Existing Astropy
scripts can opt in with `uv run python -m rastropy --scope transit-search --audit search.py`.
The notebook additionally enabled the existing clipping and binning
scopes in both Rust builds.

The [previous build](https://github.com/BowangLan/rastropy/commit/e8407e978f574c3fec178812c9601558b943ef20)
was already accelerated. The new code improved the two search cells by
1.157× relative to that build. The full notebook ratio of 1.029× misses
the predeclared 5% threshold for an incremental gain. The additional
ZTF speedups over the previous build ranged from 1.472× to 1.859×.

## Survey workload

The [ZTF driver](../../../benchmarks/transit_survey.py) includes the search,
mask and model on real r-band samples. File loading is excluded. The
tier names describe computational load, with overlapping stars across
tiers. The number of reference windows counts every start and duration
that the reference grid visits.

| Tier | Stars | Visits | Period trials | Reference windows | Stock / current |
|---|---:|---:|---:|---:|---:|
| Medium | 1 | 77 | 2,048 | 161,684,475 | 61.605× |
| Large | 8 | 1,253 | 16,384 | 1,293,475,800 | 42.780× |
| Super | 32 | 4,144 | 65,536 | 5,173,903,200 | 50.421× |

The two independent Astropy controls met the 5% interval criterion at
every endpoint. Each of the 108 survey and 36 notebook processes,
including correctness runs, matched the recorded same-host reference
observations. Each notebook comparison covered all 17 code cells,
15,836 numeric array references, 17 object array references and nine
inline plots. In a [separate differential run](PROOF.md#reproducing-the-real-array-comparisons),
both fast objectives matched for all seven outputs on the two Kepler
grids and 32 ZTF light curves.

These are empirical results on specific builds and machines. They leave
unobserved state and full input-domain equivalence open. The three ZTF
tiers are supplementary, and the [project score](../../workflow-notes/project-results.json)
remains **0 of 10** at 100×. No measurement estimates the share of
astronomers using this pipeline.

## Why the notebook digest changed between machines

The earlier [Kepler replay](../development272/README.md) ran from a
different checkout. Lightkurve stored absolute FITS filenames in its
metadata. [A separate diagnostic](paths.py) visited the saved reference
snapshots in memory. It replaced just the leading checkout directory
in 295 `FILENAME` fields pointing to the 17 checksummed products.
The resulting [digest](paths.json) is identical to that recorded by
all 36 GitHub notebook runs. The diagnostic leaves the raw files,
timing records, cell outputs and the strict within-run checks unchanged.
The survey digests matched across both machines directly.

To repeat that diagnostic on a pair of checkouts, retain the first
capture's observations and supply the second checkout's absolute path
as `--target`. Compare `translated` with the second stock sample's
`observation`. The compact archive preserves hashes and counts. Raw
notebook captures and third-party data remain local to each rerun.

## Audit offline

From the repository root with the locked uv environment installed, run

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development278
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify_archive.py"
node "$study/check_chart.mjs"
```

The [raw timings](measurements.json) came from
[revision aefabb7](https://github.com/BowangLan/rastropy/commit/aefabb7a1f656be3b12027e471742fc34323db0c).
The verifier checks the SHA-256 of canonical JSON against the public
job log, then reconstructs the schedules, build identities, observation
checks, bootstrap intervals and decisions. It also rejects 22 deliberately
altered records. To repeat the timing experiment, follow the
[reproduction steps](METHOD.md#reproduction) and use
`python "$study/report.py" --fresh "$out/records"` in the same uv
environment. The original publication and a new run are separate studies.
