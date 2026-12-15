# Photutils complete prepared-recipe timing

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

The private Gaussian candidate has no demonstrated whole-recipe speedup in this
run. All 24 executions passed the declared output gates, but the two Astropy
controls failed the frozen noise screen. The Rust interval includes both a
slowdown and a speedup. No candidate is promoted and no project vote is earned.

| Comparison | Median ratio | Paired bootstrap 95% interval | Decision |
|---|---:|---:|---|
| Astropy A1 / Astropy A2 | 1.5102 | 0.9236–1.9288 | Noise screen failed |
| Astropy A1 / private Rust | 1.2341 | 0.6784–1.4576 | Inconclusive |

These are descriptive results from seven paired shuffled rounds, with one
warmup per role, seed 20261207 and 2,000 paired bootstrap resamples. The frozen
whole-recipe screen requires the A/A median ratio within 0.95–1.05; its interval
and effect/noise checks remain recorded. The separate
[Gaussian scaling matrix](gaussian-scaling09.md) uses a different,
stricter A/A interval rule. Neither policy was changed after measurement.

The source is the same 35 selected Photutils units used by the
[matched correctness replay](photutils-gaussian09.md):
33 doctest statements, the disclosed NumPy prerequisite and the complete fresh
plot block. Both original synthetic 300×500 images retain their 100 sources,
original parameters and three aperture positions. This is a prepared recipe
with warm imports, rather than a process-start or complete Sphinx build time.

One continuous timer includes source execution, expression representation and
display capture, a shallow collector, Rust scope construction/entry/exit,
controlled clock and renderer contexts, all four savefig/render/write calls,
and the original plotting helper's internal artifact hashing. No intervals are
subtracted. Imports, compilation, runner preparation, preclock GC collection,
heavy state observation and additional postclock verification are outside the
timer. Selected plot arrays and positions remain shallowly referenced until
postclock checking; this disclosed lifetime adaptation applies to every role.
GC collection occurs before each call; automatic GC is disabled inside the
clock and restored afterward. Shared imports and global caches persist between
the interleaved roles.

The postclock gates compare all 35 capture and compilation records, source-unit
order and final D33/P01 namespace/type ledgers, the two final observed graphs
under the declared address relocation rule, five controlled clock calls,
restoration, and four actual
render files. Persisted JSON is decoded before comparison with the streamed
reference JSON. Every Rust execution records 202 Gaussian calls, 200 native
attempts and accepts, and two scalar fallbacks. The C counting shim used by the
earlier correctness replay is absent from these timings.

The admitted private native binary has SHA-256
`484cf5e68d5a4270e255b608f6ce5d13544419574b1e9cae4b602330d426af8d`.
It computes the grid polynomial only; Astropy's original NumPy prelude and
exponential/amplitude suffix remain. Released Rastropy 0.9.0 is not timed or
modified by this experiment. The installed historical Rastropy distribution
is authenticated as part of the environment and is not imported.

The matched replay's strict captured-subset agreement does not establish full
Python-process equivalence. Unknown private/figure/global objects, lazy and
registry state, reflection, allocator effects, arbitrary concurrent mutation,
natural wall-clock behavior and full Sphinx execution remain unproved. Raw
address and infrastructure differences are retained. Fixed UTC clock,
SOURCE_DATE_EPOCH and SVG salt are explicit external-input adaptations, rather
than changes to reported output values.

The first launch failed before scientific execution because the Root wrapper
had not preloaded `common`. Its source and failure evidence remain. The corrected
wrapper passed a three-role boundary gate before the single fixed timing run.
No timing retries, input resizing, source-policy relaxation or default hook
installation followed the inconclusive result.

The monitor covers only owned process groups, with sampled 1024 MiB RSS,
768 MiB available-memory floor, 1792 MiB entry headroom, 2 GiB free disk,
0.25-second polling and an 1800-second watchdog. These are soft controls and
can overshoot. Runtime and resource authentication is not an OS-wide file-read
or network-isolation proof.

evidence.tar.gz (archive file `evidence.tar.gz`) retains the frozen source and pinned external
dependencies, failed launch, successful gate, all actual calls and render files,
admissions, monitors, Root launchers and independent source/gate/timing reviews.
source-index.json (archive file `source-index.json`) identifies each origin and hash.
Parent verification (archive file `../photutils-whole09.parent-verification.json`) checks every
decoded archive member against its origin using bounded streaming reads.
The installed environment and wheelhouse are excluded; their exact dependency
and resource pins remain in the retained admission documents. Archive integrity
is a storage audit, not a new numerical equivalence proof.
