# Public workflow records

The [workflow guide](../workflow-mix.md) describes the original ten
projects and the [results snapshot](project-results.json) records the
scientific progress, comparisons, native dispatch and speed evidence for
each. The engineering target is nine qualifying projects out of ten.
The [three-lens notebook](../benchmarks/development298/README.md) gives
the snapshot **one qualifying speed vote out of ten**. A project with
several input sizes still counts once. The number of people who use
each workflow is unknown. Full-state equivalence remains unproved.

The [WCS measurements](../benchmarks/development304/REPORT.md) repeat
the selected Reproject guide with header preparation enabled and
compare against projection plus interpolation alone. The results for
single headers and FITS footprints add no project votes.

The [Kepler indexing measurements](../benchmarks/development303/REPORT.md)
use observed event lists, an export pipeline and simulated scale tests.
They add no votes to the Lightkurve transit workflow.

The [TESS measurements](../benchmarks/development302/REPORT.md) compare
center-of-mass tracking and image cutouts with the original functions.
They stay separate from the selected Photutils aperture workflow.

The [integrated Gaussian measurements](../benchmarks/development301/REPORT.md)
include artificial stars on the M67 plate and two smoothing operations.
These experiments exercise a separate sampling option. The original
aperture and spectroscopy guides still determine their project results.

The [spectral moments study](../benchmarks/development300/README.md)
keeps the H I analysis and the Herschel variant under the same
spectral-cube entry. The [records](../benchmarks/development300/REPORT.md)
distinguish the time to make three maps from the time to execute and
draw the tutorial. Neither adaptation includes the original ESA query.

The [unit parsing comparison](../benchmarks/development299/README.md)
adds a replay of the same Lightkurve program on one CPU. The ledger
preserves the earlier grid measurements and records the
[new process timings](../benchmarks/development299/kepler.json)
separately. The loading cell, the two searches, the table reads and
the individual parsing measurements earn no additional votes.

The [parallel M17 replay](../benchmarks/development290/README.md)
and [FITS sampling study](../benchmarks/development291/README.md)
share one Reproject entry. Only the eight-tile guide contributes to
the project assessment. The other sizes and mapping calls measure
costs within that workflow.

Start with the source studies for [imaging](imaging.md),
[spectroscopy, radio and solar work](spectroscopy-radio.md),
[time-domain astronomy](time-domain.md) and [cosmology](cosmology.md).
They describe the source selection at the time of the study. Later
execution results appear in the [guide](../workflow-mix.md).
The [lensing](../benchmarks/development264/lensing/README.md) and
[radio](../benchmarks/development264/radio/README.md) entries include
subsequent observations. The [index](index.json) retains the original
ledger digest and records the [supplement](../benchmarks/development264/observations.json)
separately.

The lensing entry keeps the [first complete replay](../benchmarks/development275/README.md)
under `controlled_replay`. The [flat model study](../benchmarks/development280/README.md),
[distance study](../benchmarks/development281/README.md),
[posterior density study](../benchmarks/development289/README.md)
and [prediction study](../benchmarks/development295/README.md)
repeat the same notebook. The ledger stores paired ratios and wall times
for each. The last two check all 53,817 density queries and results.
The prediction study also checks all three inputs to each hyperparameter
likelihood, including the relative distance modulus.
The [ensemble study](../benchmarks/development297/README.md) repeats
that notebook on one CPU and separately on four CPUs. Its five
audit visits compare all 200 moves, including accepted walkers and
both random states. The index pins its [raw observations](../benchmarks/development297/notebook.json)
and [paired intervals](../benchmarks/development297/results.html).
The [next comparison](../benchmarks/development298/README.md) runs the same
emcee scope with two Rust builds. The [records](../benchmarks/development298/notebook.json)
and [intervals](../benchmarks/development298/results.html) update the
same project. Only the complete single-CPU result against stock enters
its vote. The other sizes, parallel settings and sampling clock
provide diagnostics.
The [stock replays](../benchmarks/development281/README.md#reproducibility-across-machines)
check how the log probabilities vary across machines. Supplemental
catalog calculations and repeated notebook runs add no project votes.

The Photutils entry preserves the original uncontrolled result and the
[inconclusive 35-block replay](../benchmarks/development266/README.md).
The [follow-up](../benchmarks/development296/README.md) measures both
Gaussian rendering and display percentiles. The index pins the
[hosted timing](../benchmarks/development296/guide.json) and
[local repeat](../benchmarks/development296/replica.json). Only the
hosted result contributes to the existing project entry.

The CCDProc entry retains the previous dispatch and adds two series
of the [31-statement reduction guide](../benchmarks/development267/README.md).
The index pins [all paired samples](../benchmarks/development267/measurements.json),
including the original series that failed the stock stability screen.
The new observed detector comparison is a separate pipeline.

The Specutils record retains the historical experiment and adds a
[controlled SDSS quickstart](../benchmarks/development268/README.md).
Its [paired results](../benchmarks/development268/measurements.json)
and [initial incomplete series](../benchmarks/development268/first-attempt.json)
have separate checksums. An input cutoff prevented the first build
from accelerating the entire solar atlas. The follow-up measured all
sizes again after a guard change.

The [Reproject replay](../benchmarks/development269/README.md) measures
the selected eight-tile example with a public WCS cache. Its
[records](../benchmarks/development269/measurements.json) include
two smaller field cuts for scaling. Only the full example appears in
the ledger. The earlier private projection results are preserved in
`historical_10`.

## Reading the evidence

* The [project profile](../workflow-evidence/profile.json) fixes the
  project IDs, repositories, revisions, recipes and weights. Its
  execution fields reflect the initial selection date.
* The [original import inventory](../benchmarks/development211/downstream-imports.json)
  and [direct-call index](../benchmarks/development218/direct_calls.json)
  cover the same 49 files. The scanner found 563 calls to 117 targets.
  Twenty-four targets appeared in at least two projects. This small
  historical source sample differs from the [later API survey](../../checks/public_api/README.md).
* The [notes index](index.json) records the SHA-256 of each historical
  document and its public edition. The public copies preserve the
  historical results, point to published reports where available and
  identify references to archive files. Local filesystem locations are
  abbreviated. The results snapshot retains selected project fields and
  omits host-specific execution logs.
* Large input arrays, third-party source bundles, host transcripts and
  intermediate execution archives remain outside Git. An archive
  filename in a report identifies the supporting artifact at the time
  of the experiment. Commands in historical reports can depend on that
  artifact or an older build.

## Check the public files

The first command needs only Git, uv and a Python interpreter. It
checks tracked file links, edition digests, project selection, votes,
the direct-call references against the recorded source index and the
two replay comparisons. Use Python 3.11 or later.
The second command uses the [locked Python 3.12 environment](../../README.md#install-with-uv).
It checks the scanner and the shared call targets against Astropy in both
backend modes.

```sh
uv run --locked --no-sync python -m checks.workflow_notes
uv run --locked --no-sync python -m pytest -q \
  docs/benchmarks/development218/test_direct_calls.py -k 'not test_replay'
```

The additional `test_replay` regenerates the entire call inventory.
It needs the original source tarballs named in the
[archive manifest](../workflow-evidence/source-index.json). The full
local check with the archives passed all 61 tests. Public verification
can check the index and the 60 remaining tests without those bundles.
