# Numeric FITS tables on Kepler and H.E.S.S.

For Kepler-69, adding the column scope to accelerated Gaussian Bayesian
Blocks reduced the median time for 17 quarters from **109.0 to 70.5 ms**.
Stock Astropy took **17.85 s**. The median paired gain over stock was
**253.08×** with a 95% bootstrap interval of 244.47–255.41×. The
incremental gain over accelerated fitting was **1.54×** (1.49–1.57×).

| Kepler quarters | Retained points | Fit acceleration only | Fit and columns | Increment from columns |
|---:|---:|---:|---:|---:|
| 2 | 5,123 | 26.76× | 38.16× | 1.42× |
| 5 | 16,554 | 61.79× | 92.79× | 1.51× |
| 17 | 58,938 | 163.90× | 253.08× | 1.54× |

All three columns of ratios cover FITS input through ECSV output. Compare
methods within the same job. The [earlier fit study](../development293/README.md)
used different hosts. On the largest job the read and normalization
step alone dropped from 78.85 to 41.04 ms. The two-quarter read step
was inconclusive because the interval for repeated stock calls extended
to 1.060×. Its full workflow passed the control check.

| H.E.S.S. files | Binary tables | Values checked | Columns alone vs stock | Full FITS scope vs stock |
|---:|---:|---:|---:|---:|
| 4 | 20 | 636,557 | 1.172× | 1.192× |
| 32 | 160 | 5,801,741 | 1.154× | 1.176× |
| 105 | 525 | 17,985,970 | 1.160× | 1.184× |

The [event and response audit](../../../examples/hess_table_audit.py)
reads gzip files, checks times and event fields, examines response grids
and writes one row per observation. All 105 files took 1.814 s with stock
Astropy and 1.529 s with the full FITS scope. The extra gain from adding
the header scanner to the column scope fell below the preset 5% threshold
at every size. Neither decompression nor the payload checks use this
new Rust code.

[Timings, controls and intervals](REPORT.md) · [Interactive comparison](results.html) ·
[Protocol](METHOD.md) · [Domain and proof obligations](../../fits-columns.md)

## Verify the measurements

The [public jobs](https://github.com/BowangLan/rastropy/actions/runs/49945915578)
ran [8e09743](https://github.com/BowangLan/rastropy/commit/8e0974328b3ef0af3f9654c6270431ff143a604f)
on one logical CPU per job. The three JSON records include the warmups,
12 paired rounds, process memory high-water marks and hashes. The
[manifest](manifest.json) ties them to the measured sources and independent
local checks. The [verifier](verify.py) compares the historical source digests
for the two shared registration files to the manifest.
Other measured files are checked against the checkout too.

All 288 timed calls and 24 warmups matched their reference outputs,
including exported bytes. The [Kepler solution](../development293/manifest.json)
has 328 edges on the full series. Before timing, [qualification](qualify.py)
compared lazy and loaded state and every field across stock and two FITS
scopes. This covered 1,386,040 field values across 340 columns on all
17 quarters and 2,730 columns on the full H.E.S.S. archive. The smaller
selections overlap those files.

Use a Linux checkout with uv, Rust and Node. These checks use the recorded
measurements and synthetic metadata boundaries, without the astronomy files.

```sh
study=docs/benchmarks/development294
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/limits.py" | cmp - "$study/limits.txt"
node "$study/check_chart.mjs"
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_columns.py
```

The verifier also rejects 66 deliberate corruptions. CI compares outcomes
and warning messages for [eight installed Astropy FITS suites](upstream.py)
in separate processes. Locally both arms passed 545 tests, skipped eight
and excluded two high-memory cases. The tests and archived hashes provide
empirical evidence. The argument about how the column indices and quoted
values map to Astropy is limited to the [stated input domain](../../fits-columns.md).

## Repeat with archive data

Use the same shell variables, with curl and taskset available. Allow time
for the quadratic stock fits. Each job needs a fresh JSON output path.
The smoke check fetches both datasets and runs one warmup per arm.

```sh
out=$(mktemp -d)
for tier in smoke medium large super
do
    bash "$study/measure.sh" "$tier" "$out"
done
uv run --locked --no-sync python -B "$study/analysis.py" --folder "$out"
```

To check inputs, table state and the H.E.S.S. product independently,
run the first command below after setting the data path. Add
`--repeat-kepler-fits` to recompute the stock edges at all three sizes,
as in the [live regression test](../../../.github/workflows/lightkurve-fits.yml).
This comparison uses the same JSON representation for live and archived
array shapes and strides. It checks the values, layout, edge and file
hashes at every size.
The last two commands demonstrate the scopes on unmodified Astropy imports.
The standalone H.E.S.S. example uses filename order. The benchmark reads
the four Crab observations first to keep the smaller samples nested.

```sh
export KEPLER_DIR=docs/benchmarks/development209/raw/kepler69-acquisition209/mastDownload/Kepler/kplr008692861_lc_Q011111111111111111
PYTHONPATH=. uv run --locked --no-sync python -B "$study/reference.py" "$KEPLER_DIR" "$out"
uv run --locked --no-sync python -m rastropy --scope fits-columns --scope bayesian-blocks --audit examples/kepler_blocks.py "$KEPLER_DIR" "$out/edges.ecsv"
uv run --locked --no-sync python -m rastropy --scope fits --audit examples/hess_table_audit.py "$out" "$out/quality.ecsv"
```

## Lightkurve transit notebook

The [separate replay](notebook_check.py) runs the original
[17 cells](../development215/notebook/exoplanets-identifying-transiting-planet-signals.ipynb)
in fresh stock and accelerated processes. It supplies the saved search
result and 17 checked Kepler files. No live query runs. The candidate
keeps the [existing transit, clipping and binning scopes](../development272/README.md)
and activates FITS columns around the execution and capture of each cell.
The check requires the original class bindings after each exit. Cell 8
used Rust for 34 binary table definitions and Python for 17 record
definitions. Both period searches used Rust.

The [comparison](notebook.json) matched all 17 cells, including nine
inline plots, 15,836 numeric array references and 17 object array
references per process. These include repeated views of the same data.
The [verifier](../development215/notebook/check_saved.py) checked 539
unique numerical blobs per process. It compares selected state, warnings,
standard streams and display data, excluding clocks. This is a parity
check. Live service responses, unobserved state, other frontends and
the time for a full transit search with these scopes remain open.

Run the [same check as CI](../../../.github/workflows/lightkurve-fits.yml)
from the root of the repository. It uses the pinned notebook environment.
Keep the local output directory to inspect the detailed comparisons.

```sh
out=$(mktemp -d)
bash docs/benchmarks/development294/check_notebook.sh "$out/kepler"
```

## Interpretation and data credits

The star comes from the [MAST transit tutorial](https://spacetelescope.github.io/mast_notebooks/notebooks/Kepler/identifying_transiting_planet_signals/identifying_transiting_planet_signals.html).
The [Kepler file reader](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.io.kepler.read_kepler_lightcurve.html)
and [Astropy FITS table guide](https://docs.astropy.org/en/stable/io/fits/usage/table.html)
describe the underlying data. Finding changes in flux and auditing event
files differ from the complete transit search and spectral fit. Both
original [project outcomes](../../workflow-mix.md) retain their weights.

This work made use of data from the H.E.S.S. DL3 public test data release 1 (HESS DL3 DR1, H.E.S.S. collaboration, 2018).
See the [software test data terms](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/)
and [release paper](https://arxiv.org/abs/1810.04516). The archive and its
original README stay local. This audit makes no scientific claims about the sources.
