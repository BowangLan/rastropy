# Unit parsing in astronomy software

Astropy's `Unit` occurred at 233 call sites in seven of the ten
[profiled releases](../development229/SURVEY.md). The new
[unit parsing scope](../../unit-parsing.md) handles common compound
expressions in Generic and FITS formats. It also filters impossible
suggestions before Astropy ranks misspellings. This can save work in
ordinary table reads, even when a reader uses silent error handling.

The [timing report](REPORT.md) separates data ingestion and individual
parses from a [Lightkurve science tutorial](https://lightkurve.github.io/lightkurve/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.html).
Open [results.html](results.html) locally to change workloads and compare
against repeat stock or the existing accelerated notebook. The
[method](METHOD.md) and [measurement code](https://github.com/BowangLan/rastropy/tree/12278a06d96f08132df250e26a05e3b818fc6f0c/docs/benchmarks/development299)
were public before the [hosted measurements](https://github.com/BowangLan/rastropy/actions/runs/50031233847).
See the [proof obligations](PROOF.md) for the distinction between
arithmetic guarantees and observed behavior.

## How to interpret the results

**The full Kepler-69 notebook improved by 1.801× over stock. Adding
unit parsing alone to the other accelerators had no measurable effect
on this total.** The paired incremental ratio was 0.999× with a 95%
interval of 0.985–1.011×. The stock control passed the stability check.
The 17 original cells, including nine plots, matched on the selected
observations in all 36 processes. Even removing the complete loading
and two transit search cells leaves 15.035 seconds at the median if all
other costs stay fixed. The 100× budget is 0.341 seconds. Startup,
verification and work outside the cell timers alone took 8.378 seconds.

The joint stock observation digest on this host differs from both the
[first reference](../development272/measurements.json) and
[earlier grid study](../development283/kepler.json). The
[digest](../development272/report.py) covers per-cell records, displays,
standard output and standard error, excluding clocks. A difference can
occur in any of these fields. The archives alone do not identify which
field changed or establish cross-host correctness. Same-host results
are the basis for the comparisons here.

The same 306 nonempty unit strings occur across 17 Kepler files. On the
validation visit, the new filter handled three distinct unknown names
and reused the resulting suggestions 150 times. Astropy still created
the warnings, unrecognized units, tables and metadata. Parsing the
strings in isolation ran **9.129×** faster. Reading all 17 files ran
**1.147×** faster. The [SDSS DR12Q superset](https://www.sdss4.org/dr12/algorithms/boss-dr12-quasar-catalog/)
has 546,856 rows but needed the filter only once. Its timing interval
includes equal time. The number and content of headers matter more to
this optimization than the number of records.

The [102 source literals](literals.json) comprise 56 calls from Gammapy,
35 from Specutils, ten from SunPy and one from Lightkurve. These are the
calls with one literal positional string and no keywords. The scoped
run recognized 60 compound expressions. Another 28 succeeded without
the recognizer. The default registry rejected 14 calls at two distinct
unknown spellings. A package-specific registry can accept them. Including
these diagnostics gave an **8.025×** ratio. Replaying just the successful
calls gave **1.739×**. Neither measurement estimates the speed of those
four packages.

## Verify from a checkout

Use Python 3.12 with a Rust toolchain and Node. Run from the root. The
`--git` option reads historical sources, so it needs the measured commit
in the clone. Omit that option for a shallow clone. The offline checks
verify the pinned records, experiment files, clock relationships, paired
launch schedules, observed outputs, dispatch counts, deliberate corruptions,
interval estimates and rendered data. The timing archives retain hashes
and comparison results. Regenerating the original bytes and outputs
requires a new measurement.

```sh
set -euo pipefail
export PYTHONPATH="$PWD"
study=docs/benchmarks/development299
uv sync --locked --python 3.12 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/reporting.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --locked --no-sync python -m pytest -q tests/test_unit_text.py tests/test_native_buffers.py
uv run --locked --no-sync python -B "$study/grammar.py" | cmp - "$study/grammar.txt"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
outcomes=$(mktemp -d)
for arm in stock scope; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$outcomes/$arm.json"
done
cmp "$outcomes/stock.json" "$outcomes/scope.json"
```

To reconstruct the input strings from the original PyPI source archives,
use the existing [release index](../development229/releases.json). The
source scan and extraction use Python's AST and verify checksums without
executing the downloaded code.

```sh
work=$(mktemp -d)
uv run --locked --no-sync python -B docs/benchmarks/development229/packages.py "$work/src" "$work/calls.json"
cmp "$work/calls.json" docs/benchmarks/development229/raw/calls.json
uv run --locked --no-sync python -B "$study/extract.py" "$work/src" | cmp - "$study/literals.json"
```

## Repeat the measurement

Use a clean Linux checkout of the [measured commit](https://github.com/BowangLan/rastropy/tree/12278a06d96f08132df250e26a05e3b818fc6f0c)
with curl, unzip, taskset, uv and Rust. The two jobs use different
dependency locks. Run each with its own clean checkout or sequentially.
The launcher prepares virtual environments and pinned Kepler and SDSS
inputs. It writes the raw observations, terminal records and summary to
fresh directories. Allow several gigabytes for the notebook. Absolute
times, platform details and binary hashes may vary.

```sh
study=docs/benchmarks/development299
work=$(mktemp -d)
bash "$study/measure.sh" tables "$work/tables"
bash "$study/measure.sh" kepler "$work/kepler"
```

Return to the current checkout, keeping the absolute `work` path above.
Run the following to check completion, provenance, controls, timings
and within-run parity, then emit fresh paired ratios. It requires the
same measured revision and launch schedule. The report identifies
the host for each job. The [table archive](tables.json),
[notebook archive](kepler.json) and [checksums](pins.json) describe
the published measurements and remain unchanged.

```sh
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/reporting.py" --repeat "$work"
```
