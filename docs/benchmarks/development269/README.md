# Reprojecting the Omega Nebula with Astropy

The [Reproject mosaicking guide](https://docs.astropy.org/projects/reproject/en/stable/mosaicking.html)
builds an image from eight overlapping 2MASS observations. Its examples
place the same tiles on the same celestial grid three times. We tested
[reusing the coordinate transforms](../../wcs-reuse.md) while leaving
file loading, interpolation, background estimation, coaddition and
plotting with the original libraries.

[Measurements](REPORT.md) · [Interactive comparison](results.html) ·
[Protocol](METHOD.md) · [All worker records](measurements.json)

## What changed

The [earlier projection experiment](../../workflow-notes/reproject-m17-controlled10.md)
recomputed transforms in Rust. Three output images differed from Astropy
by up to 0.0001220703125. This public scope calls WCSLIB on a miss.
On a hit Rust copies the previously computed coordinates. This requires
the same guarded model, direction, origin and coordinate bytes.
Neither the input flux nor any output mosaic is cached.

In each full run the cache stored 32 transforms and served 64 repeats.
The other 168 calls went to Astropy. After scope exit no grid bytes
remained in the cache. All 24 full-guide workers produced identical
digests for the six image and footprint arrays and for each of PNG,
SVG and PDF. The two smaller cuts each agreed on all four arrays in
their own 24 workers. This is empirical agreement on observations within
each tier. It assumes SHA-256 collision resistance. The earlier result
remains a separate experiment with a different observation set.

## Reading the measurements

The complete eight-tile example took a median 41.079 s with stock
Astropy, 40.194 s with its independent control and 31.502 s with reuse.
The observed ratio was 1.304×. The 95% interval for the two stock
workers was 0.752–1.076, outside the required 0.95–1.05 band. All
three sizes are **inconclusive** under the published rule.

There is a first-pass cost. In the full guide the initial coadd took
8.251 s with stock Astropy and 9.093 s with reuse. The last coadd
with background matching took 7.878 s and 3.474 s respectively.
These are separate medians. The peak process footprints were 620.2 MiB
and 1,204.2 MiB, including setup and verification. Of the latter,
514.3 MiB was the maximum payload held in the grid cache. For a
single pass or a tight memory budget leave the scope off.

The full example has one place in the [ten-project selection](../../workflow-mix.md).
The two smaller cuts characterize scaling on that field. None of the
three comparisons establishes a 100× improvement. This study measures
offline computation with a populated download cache. Fresh network
requests, other fields, non-repeating transforms and arbitrary WCS
features can have very different costs.

## Verify

The [timed revision](https://github.com/BowangLan/rastropy/tree/1168fb07178c5ca55aad59bf273530c0bb5d3328)
includes the protocol, worker, manifest, driver and dependency lock.
The Linux release wheel used for measurement had SHA-256
`9d53a12d62366c7595175017492d287e633ccf93a2af1f39d0e540f112116692`.
The records identify the loaded native extension separately. A development
pilot failed while looking up package metadata in a local build. We
corrected version capture before committing the protocol.

### Interruption and restart

The [first driver](first-attempt.txt) exited with signal status 143
after accepting 52 complete workers. The next worker, full-guide
round one with reuse, had started but left no result. The cause of
the signal is unknown. We reran that worker, preserving all 52
completed samples. The [continuation script](resume.py) checked
every earlier file against the event journal before appending results.
It used the original worker command, CPU, thread limits, inputs, wheel,
checkout and order. The remaining workers ran in two groups of ten.
A pause within a paired round can increase timing noise. The archive
contains only complete samples. The timed revision identifies the
worker and original series code. The continuation was a separate
script, added here with the evidence. The audit checks journal
digests after samples 52 and 62. Its environment checks compare
the start and end of each segment. The initial driver exited before
writing a final environment record.

The [audit](report.py) reconstructs each individual worker record using
the shared build and observations, checks its digest and regenerates
the order and statistics. The [index](../../workflow-notes/index.json)
records the hash of the entire archive. These checks detect drift.
They cannot prove that any past execution took place. For fresh
measurements follow the [reproduction steps](METHOD.md#reproduce).
For local verification of the published records use the following
commands from a checkout with uv, Rust and Node.js.

```sh
s=docs/benchmarks/development269
uv sync --locked --python 3.12
uv run --locked --no-sync python "$s/report.py"
node "$s/check_chart.mjs"
uv run --locked --no-sync python -m checks.workflow_notes
uv run --locked --no-sync python -m pytest -q tests/test_m17.py tests/test_m17_evidence.py tests/test_wcs_reuse.py tests/test_wcs_cache_state.py
uv sync --locked --project "$s/consumer" --python 3.12
PYTHONPATH="$PWD/src:$PWD" uv run --locked --no-sync --project "$s/consumer" --with pytest==9.2.0 python -m pytest -q tests/test_m17_coadd.py
```

The [offline consumer test](../../../tests/test_m17_coadd.py) changes the
image data and shifts the WCS of one tile between passes. It checks that
reuse preserves the changes in both flux and coverage. The
[contract](../../wcs-reuse.md) describes the assumptions required for
other inputs and the remaining uncertainties around hidden WCS state.
