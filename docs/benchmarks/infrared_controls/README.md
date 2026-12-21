# Which infrared sources would need a closer look?

The [first search](../infrared_survey/README.md) used 823 published
flare hosts. To estimate how much follow-up the same program might
generate on other objects, we paired 582 hosts with 582 nearby sources
of similar color, brightness and measurement quality. We kept each
pair even if a light curve was too short to fit. The comparison sources
have **unknown variability**. A flag could be a genuine flare.

[Selection and outcomes fixed before fitting](METHOD.md) ·
[Host decisions](selection.csv) · [Matched sources](pairs.csv) ·
[Eligible choices](eligible.csv) · [Data credits](METHOD.md#data-credit)

## Which sources entered?

| Starting from the 823 published hosts | Hosts |
|---|---:|
| No bare AllWISE name to query | 147 |
| Failed the catalog quality rule | 10 |
| No qualifying neighbor | 84 |
| Matched without replacement | **582** |

The [117 NEWS requests](queries.json) returned 89,980 rows across
676 cones. A source can appear in multiple cones. The eligible file
retains 676 counterpart rows and 7,224 options. The [matching code](catalog.py)
orders the candidates by the registered cost and resolves ties without
using exposures. It reproduces the final assignments from the stored
eligible rows. To verify that no eligible row was omitted requires
the original archive responses or new queries.

Two six-position requests beginning at offsets 264 and 594 returned
truncated records. We rejected those responses and obtained the same
centers in pairs. The IRSA service returned a database error for the
NEOWISE request beginning at 256. We discarded that response and
repeated the same request. No source was replaced. The archive can
change and a later download may differ.

The [47 exposure requests](field.json) returned 23,380 AllWISE and
192,169 NEOWISE exposures. Both archives returned rows for all 582
comparison sources. We combined these [215,549 exposures](field.csv.xz)
with 224,322 exposures from the matched hosts. The FITS table has
439,871 rows before cleaning. An archive match does not guarantee
enough usable visits to fit a light curve.

Only **278 comparison sources** and **565 hosts** retained at least
two visits. The [coverage analysis](COVERAGE.md) reports where
observations were lost and keeps the all-pairs denominator visible.

## Verify the inputs locally

From the repository root in the [locked environment](../../../README.md#install-with-uv),
run the following commands. The first reconstructs the paired table
from the archived photometry. The second checks the matching rules
and selection, including missing visits, thresholds and noisy controls.

```sh
uv run --locked --no-sync python -m docs.benchmarks.infrared_controls.sample
uv run --locked --no-sync python -m pytest -q tests/test_news_pairing.py tests/test_infrared_pairs.py
```

To obtain fresh responses from [NEWS via VizieR](https://doi.org/10.26093/cds/vizier.36440069)
and [IRSA](https://irsa.ipac.caltech.edu/), choose empty cache
directories. Both programs keep failed responses for inspection. An
offline check of caches omits `--download`. These commands compare
the extracted data to the frozen files and never replace them.

```sh
uv run --locked --no-sync python -m docs.benchmarks.infrared_controls.catalog /tmp/paired-news --download
uv run --locked --no-sync python -m docs.benchmarks.infrared_controls.sample --cache /tmp/paired-wise --download
```

## Repeat the measurement

On Linux x86-64 with uv 0.13.13 use a clean checkout of the measurement
revision and a new directory. The [workflow](../../../.github/workflows/infrared-controls.yml)
runs the same command. The [launcher](measure.sh) downloads the
[public wheel](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
and checks its digest, requirements and installed files.

```sh
bash docs/benchmarks/infrared_controls/measure.sh /tmp/paired-measure
```

The [driver](run.py) builds a local FITS file without labels.
Each [worker](worker.py) starts a fresh interpreter. Two correctness
visits compare the unmodified data and the 4× and 8× injections.
Only unmodified observations enter the timing rounds. The
[verifier](verify.py) checks the journal, complete outputs, dispatch
and worker state. It can replay the fits using the exact visits from
the runner independently of local magnitude conversion.
