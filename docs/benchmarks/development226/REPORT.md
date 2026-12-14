# Exact selection boundaries for sky separations

The packaged candidate agreed with Astropy on all 20 measured inputs.
Three comparisons passed the speed and stability checks, 17 were
inconclusive and none reached 100×. The strongest result was **18.03×**
for reading a compressed quasar catalog, constructing sky coordinates
and selecting high-redshift objects. The timing includes existing Rust
table parsing and coordinate construction. It cannot isolate the cost
of the new separation kernel.

The most important numerical result was a correction at strict boundaries.
The same 22,131,360 distances gave 578,610 different decisions on the
prior wheel when probed at three thresholds per distance. The current
wheel matched Astropy's bits and all 66,394,080 decisions. The
[proof and test record](PROOF.md) explains why the earlier tolerance
could hide this discrepancy and where proof remains conditional.

[Full measurements](METRICS.md) · [Interactive plot](timings.html) ·
[Replay instructions](REPRODUCE.md) · [Verified records](AUDIT.json) ·
[Wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl) ·
[Source distribution](rastropy-0.13.0.tar.gz)

## What sped up

| Task | Astropy median | Rastropy median | Ratio and paired 95% interval |
| --- | ---: | ---: | ---: |
| SDSS file to quasar selection | 5,153 ms | 286 ms | 18.03× [16.64, 20.08] |
| ZTF catalog selection, 899,259 records | 273 ms | 189 ms | 1.44× [1.27, 1.65] |
| Adjacent directions, 100,000 simulated positions | 19.69 ms | 17.02 ms | 1.16× [1.07, 1.35] |

Including the 18.7 million ZTF quality flags brought the medians to
1.47 s for Astropy and 1.51 s for Rastropy. The 0.93–1.18× interval
includes equal time. For SDSS a direct fixed-column NumPy alternative
took 708 ms, giving 2.48× against that control. On the 100,000 adjacent
directions a direct array implementation took 15.53 ms, beating both
high-level APIs. These comparisons matter when choosing a production
pipeline.

Fourteen of the 20 workloads showed more than 5% drift between the two
Astropy medians. For example the 6.07× median ratio on a simulation of
400 short pointings coincided with 18.7% reference drift. It remains
inconclusive. The [complete table](METRICS.md) keeps these measurements,
their intervals, memory observations and control times.

## Workload selection

The [Astropy separation guide](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
motivates point-to-catalog and corresponding-pair angles. A source can
lie arbitrarily close to an inclusion boundary. All new distance cases
check angles and the resulting Boolean cut. The documentation describes
the usage. The behavioral oracle is the installed Astropy 7.2.4.

* **SDSS DR7** uses the [quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php).
  Three fixed-width columns from the compressed file supply 105,783 rows.
  The ten-degree field at (180°, 30°) contains 3,985 rows. Requiring
  redshift above two retains 972.
* **H.E.S.S.** uses [public DL3 observations](https://arxiv.org/abs/1810.04516)
  with the original Gammapy 2.2 EventList. The [Gammapy data guide](https://docs.gammapy.org/2.0/user-guide/dl3.html)
  describes this interface. Four Crab runs contain 30,129 events.
  A 0.2° cut around (83.63°, 22.01°) retains 1,131. The directions,
  pointing offsets and both selection masks agree with the
  [previous study](../development225/REPORT.md) in all 20 saved arrays.
* **ZTF DR24** uses the [IRSA object and light-curve fields](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf#page=17)
  from [one pinned shard](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet).
  The first 131,072 records and full 899,259 records use at least ten
  epochs and an open one-degree disk around (17°, −28°). They retain
  2,101 and 38,804 identifiers. The third case reads all 18,700,759
  epoch flags. Of those, 16,417,450 equal zero. Requiring ten such
  epochs retains 38,153 identifiers in source order. This field, radius
  and quality rule are benchmark choices. Each record has one direction.
  Individual epochs supply quality observations only.
* **Astroplan** follows the [observing schedule tutorial](https://astroplan.readthedocs.io/en/stable/tutorials/scheduling.html)
  and [scheduling code](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/astroplan/scheduling.py#L1002-L1009)
  from the [published package](https://arxiv.org/abs/1712.09631).
  We fixed the Apache Point Observatory location, two targets, a six-hour
  observing window and six observing blocks across three filters. The
  two scheduling algorithms produced 13 and 17 slots. Reference, scoped
  and fresh reference runs agreed on time components, transitions, output
  tables, input block state, selected cache sizes and warnings. A separate
  trace found all 20 prepared separations used scalar radians. Those calls
  delegated. Only the two degree constructors used Rust. This diagnostic
  contributes no timing row.
* **Simulations** use 400 × 250, 500 × 2,000 and 512 × 8,192 sky positions.
  The three angular tasks compare big-endian float32 events against
  one center, float64 positions against the first point in each field,
  and corresponding pairs of adjacent positions within each field. The
  first position wraps to the last for the adjacent case. A fourth task
  constructs coordinates from interleaved FITS-style columns and applies
  a ten-degree cut. No simulated input is counted as a survey observation.

## Measurement design

The generic harness used the [archived wheel](REPRODUCE.md), one warmup
and four shuffled roles per round. They were Astropy twice, Rastropy and
a direct algorithm control. There were 19, 13 and 9 rounds by simulated
size and 13 for SDSS. Array generation and setup are outside the clock.
The distance tasks start from prepared SkyCoord objects. They include
scope entry, separation, any concatenation, selection and scope exit.
The FITS-style task includes construction from in-memory columns. SDSS
includes file reading and decompression. Separate memory workers record
whole-process peak RSS. All generic controls produced identical array
bytes, dtype, shape, strides and selected flags at the gate.

[Gammapy](observed.py) uses 30 rounds for each of loaded directions,
pointing offsets, in-memory selection and file-to-selection. Only the
last includes reading files. [ZTF](ztf.py) runs 30, 18 and 12 rounds.
Each call reads the required Parquet columns and returns angles, masks,
counts and ordered identifiers. The center is prepared once. Both
drivers balance all six role orders and check every timed result outside
the timer. They lack separate peak memory runs and direct algorithm
timings. File timings reflect a warm filesystem cache.

We divide the first reference median by the candidate median. Each
95% interval uses 2,000 bootstrap resamples of whole rounds. A faster
verdict requires at least five rounds, reference drift within 5%,
improvement exceeding both 5% and twice the absolute reference drift,
and a lower bound above one. The analogous rule applies to slowdowns.
The intervals are descriptive for this host, with no multiple-comparison
adjustment. The single-thread timing drivers used fixed CPU affinity.
Simulations and the observed Gammapy and SDSS work overlapped on different
CPUs, alongside builds and tests. Shared system load limits inference.
ZTF ran afterwards while testing continued. No failed stability screen
triggered a timing retry.

## Verification and coverage

The final wheel passed 12,468 Python tests and 389 subtests in three
groups, with 11 warnings. Test identities match the original ungrouped
run. The [test history](PROOF.md) describes its one stale dispatch check.
The Rust suite passed 154 tests. Another 140 tests exercise the independent
auditor, including deliberately corrupted evidence. Rebuilding the
source distribution reproduced all 55 installed package payloads.
The [script](verify.py) checks the source archives, rebuild digests,
journal order, output manifests and independent scientific selections.

This is a working build of an Astropy-backed library. The
[API inventory](../../api-inventory.md) still lists 32 guarded, 17
partial and 54 delegated entries out of 103. The [public project
mix](../../workflow-mix.md) remains at zero qualifying projects of ten.
It needs nine. These subworkflows do not change that denominator or
support a claim about 90% of astronomers.
