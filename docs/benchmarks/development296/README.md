# Display limits for CCD images and aperture photometry

[Usage](../../image-limits.md) · [Protocol](METHOD.md) ·
[Initial measurements](REPORT.md) · [Hosted follow-up](HOSTED.md) ·
[Interactive comparison](results.html) · [Proof obligations](PROOF.md)

## What improved

The [35-block Photutils guide](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst)
went from a median **470.28 ms to 417.56 ms** in the
[first hosted run](https://github.com/BowangLan/rastropy/actions/runs/49977070788).
Its paired speedup was **1.131×** (95% interval 1.122–1.136×)
with both the Gaussian and display scopes. Against the Gaussian
scope alone, the paired ratio of 1.005× (0.997–1.007×) was inconclusive.
Each audit recorded two native scene renders and one native interval
with both scopes enabled. All 28 controlled observations matched,
including the four file renders. The local guide replica's stock
comparison failed the stability check. Only the first hosted guide
counts in the [ten-project study](../../workflow-mix.md).

The detector tasks use real [Palomar LFC frames](https://doi.org/10.5281/zenodo.3254683)
from Erik Tollerud and Matthew Craig (2019, CC BY 4.0).
Each preview reads every pixel to find the 99% interval. The largest
set has **206,069,760 pixels in 24 distinct exposures**. The
[reference reconstruction](independent.py) sorts all pixels
independently of Astropy's percentile and Rastropy's native selector.
It verifies every preview limit and decoded pixel digest, including
the separate eight-frame row correction. The full-size bitmap instead
uses Astropy's FITS converter as its reference.

All five local detector tasks had unstable stock controls. See the
[initial timing table](REPORT.md) for the raw comparisons. Each stock
control in the [hosted follow-up](HOSTED.md) passed. These are the
follow-up paired ratios relative to stock, with 95% bootstrap intervals.

| Detector task | Complete operation | Time inside `simple_norm` |
|---|---:|---:|
| One VV124 frame | 2.461× [2.435, 2.610] | 14.447× [14.370, 14.457] |
| Eight flat and science frames | 2.330× [2.325, 2.338] | 13.388× [13.358, 13.411] |
| All 24 exposures | 3.785× [3.772, 3.830] | 16.004× [15.915, 16.083] |
| Eight row-corrected frames | 1.611× [1.608, 1.616] | 2.129× [2.128, 2.133] |
| Full-size FITS to PNG | 1.034× [1.033, 1.035] | No nested timer |

For the largest sheet, median elapsed time went from 2.131 s to
0.562 s. Peak resident memory in the separate audit processes went
from 200.30 to 167.80 MiB. With the existing FITS scope already active,
adding percentile selection gave a 3.808× speedup [3.793, 3.836].
The full-size PNG converter fell below the 5% improvement threshold.
The guide on this runner measured 1.149× over stock and 1.004× over
Gaussian rendering alone. No complete operation reached 100×.

## What went into the records

The first guide and its local replica used
[95d5b22](https://github.com/BowangLan/rastropy/commit/95d5b221af51bbad8a60aad6aac8add8d373e897).
The local detector job stopped during its first stock warm-up. The
live result contained tuples of limits while the saved stock audit
read back JSON arrays as lists. The [original audit](initial.json)
preserves all four worker records and the traceback with paths relative
to this checkout. No measured detector round had started.
[da77d03](https://github.com/BowangLan/rastropy/commit/da77d0377999989d29ceccff34d16b3fd3e3f5f3)
converted the limit pairs to lists outside both clocks. All five
detector tasks then ran from the start, including the four separate
audit processes per task, using the same wheel, CPU, data and environment.
The verifier reconstructs the old driver digest from this one change
and compares the four initial observations with the new stock record.

After the first two local detector tasks showed unstable controls, a
[second hosted job](https://github.com/BowangLan/rastropy/actions/runs/49979992721)
used [483d7fa](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e)
and the [follow-up protocol](CONFIRMATION.md). It keeps the corrected
driver and repeats the full guide and all five detector workloads on one
runner. Each workload uses two stock configurations, a previous scope
and both scopes. The driver interleaves them within each round and
includes scope entry and exit. The tables separate complete operations
from time inside `simple_norm`. The samples share warmed filesystem
caches and include PNG compression where specified. They give no bound
on cold reads, untested images or frequencies in the user population.

## Check the published evidence

From the repository root on Linux with Python 3.12, uv, Node.js and Rust,
run the following commands. The records and figure checks need no FITS
files. Allow about 1 GiB of available memory for the separate
[size check](boundary.py), which runs the reference percentile on
268,435,457 pixels. Run the two upstream test modes in separate processes.

```bash
set -euo pipefail
study=docs/benchmarks/development296
consumer=docs/benchmarks/development275/consumer
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/report.py" --confirmation | cmp - "$study/HOSTED.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/boundary.py" | cmp - "$study/boundary.txt"
uv run --locked --no-sync python -B -m pytest -q tests/test_image_limits.py tests/test_native_buffers.py
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
py="$consumer/.venv/bin/python"
"$py" -Bs -m pytest -q tests/test_image_limits.py
"$py" -Bs "$study/upstream.py" stock
"$py" -Bs "$study/upstream.py" scope
```

The [record verifier](verify.py) checks 824 visits across 13 records,
including the 52 audits, 52 warm-up calls and 720 measured calls.
It validates the [digests](pins.json),
schedules, balanced order, runtime identities, observations, dispatch
counts, restoration and measurement counters. Each task also gets 16
deliberate corruptions, including edits to outputs, call counts, source
identity and the warm-up. The [chart check](check_chart.mjs) tests all
three comparisons on both hosts and timing boundaries. The mathematical
proofs cover selected order and rank properties under stated assumptions.
The tests give empirical evidence for the rest.

## Run a new measurement

From a clean checkout, use a new output directory. The script creates a
separate environment from the [measurement lock](../development266/consumer/uv.lock),
builds a release wheel, verifies its extension and checks the inputs.
For the guide only, prefix the `bash` command with `GUIDE_ONLY=1` and
omit the last command.

```bash
set -euo pipefail
study=docs/benchmarks/development296
runs="$(mktemp -d)/run"
bash "$study/measure.sh" "$runs"
PYTHONPATH="$PWD" "$runs/consumer/bin/python" -Bs "$study/report.py" --fresh "$runs"
PYTHONPATH="$PWD" "$runs/consumer/bin/python" -Bs "$study/independent.py" "$runs/frames" | cmp - "$study/independent.json"
```

An existing archive may be supplied as a second argument, and the
original `aperture.rst` as a third argument. The local host received
HTTP 403 from Zenodo, so it used the existing 155 MiB archive with
SHA-256 `373cfadcbfa4172516c146c8d07b0485e77f73a7af02712d71fc775e33fce659`.
The [extractor](detectors.py) checks that digest before extraction.
The worker checks [each file](frames.json) before and after timing.
No original detector files are included in this repository.
