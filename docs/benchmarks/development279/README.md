# SunPy reprojection and viewing angles

The [original SunPy example](https://docs.sunpy.org/en/stable/generated/gallery/differential_rotation/reprojected_map.html)
reads a real SDO/AIA 171 Å observation and reprojects it five days
forward. The experiment includes both coordinate contexts and both
rendered figures. With up to four geometry workers the median elapsed
time fell from **8.20 s to 4.72 s**. The median paired speedup was
**1.732×** with a 95% bootstrap interval of 1.724–1.743×.

The serial path also helped. It ran 1.514× faster than stock Astropy
and used a median 5.41 CPU seconds. The parallel configuration used
6.51 CPU seconds and finished sooner. The [resource table](REPORT.md)
compares these configurations to the prior release build and two
stock interpreters. Peak memory reached 678.5 MiB with up to four workers
and 694.5 MiB with stock Astropy. These measurements come from one
[public run](https://github.com/BowangLan/rastropy/actions/runs/49706121788/job/153115089609)
on a four-CPU Linux runner.

A related calculation averages μ, the cosine of the heliocentric
angle, within each observed pixel. At 1.05, 4.19 and 16.78 million
positions the paired gains over Astropy were 1.225×, 1.246× and
1.276×. All three grids sample the same 1,024 × 1,024 image at
different densities. They add no independent votes to the
[workflow mix](../../workflow-mix.md#solar-differential-rotation).
The original example remains below 100×.

## Correctness and portability

* Across 55 processes and four cases each, every checked output matched
  the initial Astropy observations on the runner. The unscored round
  checked all 28 top-level statements in the example. In the current
  build 308 calls reached Rust and 1,443 delegated to Astropy there.
  Warnings matched within each case, including the FITS header warning
  and the two warnings from fully off-disk strips in the largest grid.
* The [local stock](local-stock.json) and [local accelerated](local-current.json)
  exploratory runs on an AMD EPYC host also matched on the common
  observations. These earlier probes predate the frozen driver. In
  particular the stock probe lacks the separate map-preparation warnings.
  They are excluded from every timing and decision.
* **The stock references differ across hosts.** All three maps and both
  rendered canvases matched byte for byte, but the local example emitted
  six extra formatting warnings. The finite coverage arrays and counts
  matched for each grid. All three μ image hashes differed. The archived
  hashes cannot quantify those numerical differences or isolate the
  cause. Bitwise identity across hosts is unresolved.
* The [proof record](PROOF.md) distinguishes integer index proofs,
  assumptions on arithmetic, tests of eligible inputs and the 632 upstream
  Astropy tests that exercised delegation. The [geometry guide](../../solar-geometry.md)
  gives the opt-in API and exclusions.

## Audit and replay

The [method](METHOD.md) describes the observed input, timed regions,
balanced order, decision thresholds and commands to rebuild both
wheels. The [raw measurements](measurements.json) have SHA-256
`bc052bc7e5817910932c75c3f0dc151638385e775b7eec30f2ca02270e8bc4cb`
as printed in the public job log. The [verifier](verify_archive.py)
checks that digest, the source and binary identities, the observation
comparisons, call counts, each position and ordered transition in the
schedule, and the numbers in the [interactive comparison](results.html).
It also tests altered archives and decision boundaries.

With the root project dependencies installed, run

```sh
study=docs/benchmarks/development279
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify_archive.py"
node "$study/check_chart.mjs"
```

To analyze a fresh complete replay of the same experiment, pass its
`measurements.json` path to [report.py](report.py). The publication
digest applies only to the archived run. A replay needs the same input
versions, drivers, geometry sources, observed coverage counts and
dispatch criteria. Its reference digests are computed on that machine.
