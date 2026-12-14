# What the copy evidence establishes

## Reaching existing callers

In this replay the original Gammapy tutorial imports Astropy. The opt-in
scope intercepts ordinary copies of original WCS, ICRS and Galactic
objects. It preserves public class identities and leaves the tutorial's
source, binning and model parameters unchanged. The scoped gate recorded
160,349 Rust metadata copies and 80,431 direct WCS initializations.
Counts can overlap because a single WCS can contain a frame. Counts
cover the scope, including observers. They are not estimates of unique
scientific operations or runtime saved. The [separate profile](raw/profile/shapes.json)
saw 80,431 WCS copies without the scientific observers.

## Copy model

The [assumptions and induction argument](../../frame-copies.md) identify
which parts of Python's recursive copying reduce to bounded operations.
[graphs.py](graphs.py) checks a finite restriction independently using the
installed release. For three class keys, enumerate every set partition of
their rows. For each distinct row count `r`, enumerate every set partition
of its `2r` field references. Give each distinct sequence either list or
tuple identity. Use a fixed leaf pattern with Unicode, None, an angular
unit and a composite unit. Test both global field orders and both the
empty memo and a pre-existing keep-alive list.

| Distinct rows | Row partitions | Cases before memo variants |
| --- | ---: | ---: |
| 1 | 1 | 12 |
| 2 | 3 | 564 |
| 3 | 1 | 4,860 |

The partitions use restricted growth strings. Each new index is assigned
to an existing group or precisely the next unused group. This generates
each equality relation once by ordering groups by first appearance.
For each relation, assigning one bit per sequence generates all its
mutable and immutable variants. The [10,872 comparisons](raw/graphs.json)
check values, encounter order, repeated identities, source separation,
leaf sharing, memo keys and retained source order. This is exhaustive
for these alias patterns and the stated fixed inputs. Other inputs are
covered by a conditional argument and differential examples. No formal
verification of compiled machine code or general equivalence is implied.

## Project observations

* The two previous [stock workers](../../prototypes/gammapy-original150/REPORT.md)
  and both stock controls here have the same selected scientific and
  alias digests. [reference150.json](raw/reference150.json) hashes this
  projection independently of full metadata. Each new gate checks the
  original source spans and verifies all saved arrays. The selected
  subset contains 152 distinct array payloads and 45,144 elements.
  Deduplication is by NPY bytes. This count differs from the number of
  objects or descriptor occurrences.
* All three gates completed the joint and stacked fits with statistics
  86.11856659141594 and 8.19809348750123 respectively. The fit statuses,
  captured model state, selected array bytes, stdout, stderr, observed
  warnings and eight post-run PNGs agreed. Numerical values are retained
  at full precision in the archives.
* Each comparison of B or C against A changed 15 of the 19 raw
  checkpoints. There were 116 creation-time Julian-date component
  descriptor differences, 42 generated names, 128 CREATED values
  and 128 CHECKSUM values. The same classes occurred in the earlier
  stock pair. The verifier checks time descriptor ancestry and joins
  map fields to the observation products. It validates both FITS
  checksums in each HDU and the YAML checksum. The YAML creation
  timestamp and the creation and checksum cards in the FITS headers
  vary. **All five file hashes changed**. File data blocks and their
  padding matched, as did the other checked FITS cards in order.
* Exact selected-state parity is empirical. Hidden lazy state, the
  complete Python object and alias graph, observer purity, alternate
  backends, interactive GUI state, external downloads and modified
  library definitions remain outside the evidence. The verifier uses
  Astropy for FITS header and checksum interpretation alongside direct
  raw byte comparisons. The prior reference study also used a separate
  stored-format validator.

## Coverage denominator

[The public-code audit](../development229/SURVEY.md) covers ten packages.
The [project-balanced selection](../development254/CALLS.md) was run on this
wheel with [recomputed results](raw/transfer.json). Its 128 names account
for 2,659 of 2,848 identifiable direct call sites. Among those names
109 share Astropy bindings and 19 are distinct in this environment.
The 256 selected behavior checks cover two modes per name. The mean
held-out site coverage when selecting on the other nine projects is
61.7%. These numbers do not establish how often an accelerator actually
executes, compatibility across whole domains, or usage by astronomers.

The 103-entry [implementation inventory](../../api-inventory.md) is a
different denominator. There is no new entry for internal copy work.
No project qualifies from a selected-state comparison alone. Only
the one actual Gammapy recipe has project weight here.

