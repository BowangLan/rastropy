# Protocol for a separate energy sample

This follow-up was designed after examining the [original nine timings](REPORT.md).
The six-round intervals on the two Astropy controls were all too wide
or displaced. The task was selected because adaptive energy histograms
showed large ratios in that study. This selection limits generalization.
The new analysis leaves the original verdicts unchanged.

## Frozen before measuring

Use Fermi LAT week 448 from the [same pinned file](METHOD.md). Select
the 16,384 consecutive measurements at zero-based rows
`[3_000_000, 3_016_384)` in the ENERGY column. This interval is disjoint
from the first two million events used for energy checks. The file's
TIME column has already been used for the full-file minute series.
This is a separate sample within one observation week, on the same
machine. There is no claim of an independent observatory or host.

The one endpoint starts before scope entry and ends after scope exit.
It includes the local memory-mapped FITS open, header and length checks,
energy slice copy, file close, `astropy.stats.histogram(bins="blocks")`
and construction of a `QTable` with two energy boundaries, counts and
counts per MeV. Startup, imports, the file digest, a 512-event warmup
from the file prefix and result verification are outside the wall clock.
Peak worker RSS through the endpoint includes this setup.

Use the [dedicated runner](../../../benchmarks/photon_confirmation.py).
An initial stock A and candidate C gate must agree on all recorded
observations and C must record one native dispatch. Keep those two
records outside the estimator. Then use 12 cycles, each with the six
orders ABC, BCA, CAB, CBA, ACB and BAC. This gives 72 paired rounds
and 218 processes including the gates. A and B are separate processes
without Rastropy. C wraps the original import in the public scope,
with dispatch recording off during measurement. Each process gets
one logical CPU and thread limits of one. Run sequentially after local
test suites, build jobs and independent grid checks have finished.

Require exact agreement with the stock gate in every process on the
post-fit input, bin edges, counts and table, including digests, units,
shapes and dtypes. Treat warnings, a changed binding, missing worker,
build drift, invalid timing or output disagreement as failures. Use a
new file in exclusive creation mode. Keep every timed observation.
No interim decision, automatic retry, outlier removal or sample extension.

## Estimation

The primary ratio is median(A) / median(C). The control is median(A) /
median(B). Bootstrap whole cycles, preserving all six orders and the
three arms within each round. Draw 12 cycles with replacement in each
of 65,536 samples using NumPy PCG64 with seed 20261214. Take the
linearly interpolated 2.5th and 97.5th percentiles of each ratio.
The larger sample and cycle resampling address the short initial run
and variation over nearby rounds. Dependence across cycles and slow
machine drift are still possible.

Retain the [same two criteria](METHOD.md). The entire stock interval
must be inside [0.95, 1.05] and the lower speedup endpoint must reach
100. A qualifying measurement would apply solely to this operation,
sample and machine. It cannot replace a full project in the
[workflow mix](../../workflow-mix.md).

## Repeat

Fetch the file once as in [the primary study](METHOD.md). Run from
the repository root and choose a free logical CPU. The audit needs
only the saved journal and the source from the measurement revision.

```sh
uv run --locked --no-sync python -m pytest -q tests/test_photon_confirmation.py
uv run --locked --no-sync python -m benchmarks.photon_confirmation run --cpu 1 --output benchmark-results/confirmation.jsonl
uv run --locked --no-sync python -m benchmarks.photon_confirmation audit --output benchmark-results/confirmation.jsonl
```

## Interruption and separate replication

The [first invocation](raw/interrupted.jsonl) at
[the frozen revision](https://github.com/BowangLan/rastropy/commit/08a7d5a8ad9e0329d687d97a2928ef6e05eddde1)
started at 19:26 UTC on 14 December 2026. It exited with status 143.
There was no traceback and the origin of the termination is unknown.
All 12 durable records, two gates and ten timed observations, passed
prefix validation. The last complete record was C in zero-based round 3.
The complete audit rejected the journal as incomplete. No ratio, interval
or qualification decision was made from these observations.

The replication is a separate invocation of the exact same runner on the
same rows with the same machine, CPU 1, installed wheel, validation rules,
order, sample size, seed and estimator. This decision was made because
the original schedule did not finish. The two journals stay separate.
The new invocation starts from fresh gates and uses an empty output path.

## Replication log and recovery rule

The separate replication started on 14 December 2026 at 19:28 UTC.
The coordinator again exited with status 143. The first 56 records
passed prefix validation and the complete audit refused the short
journal. These two gates and 18 rounds end at a complete cycle.
Their SHA-256 is `5e3faf92f9a9ae5f72de2690ff41d442a5bda40b1b9a0027ddca308b23c34ddb`.
They are distinct from the 12 observations in the first invocation.

The [continuation script](continue_trial.py) checks a prefix hash, copies
the saved bytes into a new file and requests only the unsaved suffix of
the frozen schedule. It uses the original worker, clock, selection, CPU,
build, validation and order. No saved measurements are replaced. A worker
terminated without a durable observation can have started computation
before the interruption. There is no automatic retry. Further interruptions
use the same rule and retain every complete record. The gaps alter timing
conditions, so this series is diagnostic only. No result from these
interrupted runs will qualify for the speed target, even if both numeric
criteria are met.

## Diagnostic outcome

All 218 records are available in the [replication journal](raw/confirmation.jsonl).
The first continuation started at 19:36 UTC and also exited with status
143, after five additional records. The prefix of 61 records ends with
C in zero-based round 19. Its SHA-256 is
`c2dd6baddf5835731231ed92d9e004efe5a75123ff2f8bcc808a4d830f1a6556`.
The second continuation ran from 19:37 to 19:54 UTC. Both prefix hashes
match. Every saved position appears once and in the original order.
The interrupted initial invocation remains separate. It has the same
observations for its 12 corresponding positions.

**The numeric stock control also failed.** The 16,384 energy values
had 16,380 unique coordinates. All processes agreed on 19 blocks,
counts, units, arrays and table observations. The median wall times
from opening the scope through the completed table were 7.105 s in A,
6.906 s in B and 31.512 ms in C. Maximum process RSS through this endpoint
was 61.75 MiB, 61.71 MiB and 65.41 MiB, respectively.

| Comparison | Ratio of medians | Cycle bootstrap 95% interval | Numeric criterion |
|---|---:|---:|---|
| A/C | 225.48× | 206.33–239.42× | Lower endpoint reached 100× |
| A/B | 1.029 | 0.979–1.063 | Upper endpoint exceeded 1.05 |

The [summary](confirmation.json) and [verification script](verify_confirmation.py)
retain the failed decision. The script checks that the short journals are
rejected, verifies the preserved bytes, compares the two sets of scientific
outputs and recomputes the percentiles with a second indexing scheme.
Bootstrap resampling preserves complete cycles. It cannot reconstruct
the timing conditions that would have prevailed without the interruptions.

```sh
study=docs/benchmarks/development261
uv run --locked --no-sync python "$study/verify_confirmation.py"
uv run --locked --no-sync python -m benchmarks.photon_confirmation audit --output "$study/raw/confirmation.jsonl" | cmp - "$study/confirmation.json"
```
