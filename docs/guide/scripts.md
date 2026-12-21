# Run an existing Astropy script

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

Keep your Astropy imports. Run the script **once** to see which calls
take time and which scopes may help. The profiler writes its report
to standard error. Your script still writes its usual outputs.

```sh
uv run rastropy profile analysis.py
```

For example, the [ZTF walkthrough](../profile.md#try-it-on-public-ztf-observations)
fits 84 light curves from 33 published binaries. Profiling
[the original script](../../examples/ztf_blocks.py) suggests `bayesian-blocks`.
With that scope, 82 fits ran in Rust. Astropy handled the two curves
with just one observation. Both saved identical CSV files. The
[timing chart and checks](../benchmarks/adoption/README.md) show
why the benchmark withheld a speedup claim for this run.

```sh
uv run rastropy --scope bayesian-blocks --explain analysis.py
uv run rastropy --scope polynomial-fits --audit analysis.py spectrum.fits
uv run rastropy --help
```

Pass script arguments after the filename. Omit `--audit` for the script's
usual output. The [script guide](../scripts.md) includes a runnable
[SDSS example](../../examples/sdss_trend.py), combined scopes and limitations.

### Time your own script

For a **repeatable** script, the following command tries the most
expensive matching scope automatically. It executes the script up to
22 times in fresh processes. Use absolute input paths, relative
output names and no external side effects.

```sh
uv run rastropy profile --compare my-comparison analysis.py
```

Open `my-comparison/compare.html` for the timings, decisions and
output checks. [What the profiler sees](../profile.md) explains
how to select a different scope and when a speedup is withheld.

## Try FITS, WCS and a local benchmark of 23 calls

For existing scripts that create many `astropy.wcs.WCS` objects from
celestial image headers, use `--scope wcs-headers`. The
[TESS footprint example](../../examples/tess_footprints.py) writes sky
corners to ECSV. The [constructor contract](../wcs.md#reading-image-headers)
describes supported TAN, TAN-SIP and SIN images.

For sky axes and projected pixel sizes, use `--scope wcs-axes`.
The [WCS guide](../benchmarks/development360/PROOF.md) shows which
calculations still use WCSLIB, NumPy and Astropy.

The [script benchmark](../script-benchmark.md)
produces a chart and checks output bytes in fresh Python processes. Use a
repeatable script, absolute input paths and relative output names. This
example uses the [DR12Q superset](../script-benchmark.md#try-it-with-the-sdss-catalog).

```sh
uv run --locked --python 3.12 python -m rastropy.benchmark \
  --scope fits-header-copies --scope fits-header-edits --out benchmark-results/my-maps \
  examples/sdss_redshift_maps.py "$PWD/Superset_DR12Q.fits" maps
```

Open `benchmark-results/my-maps/compare.html` to see the timings.
[Compare four complete script runs](../script-benchmark.md#results-with-a-fresh-python-process),
including Python startup. With the DR12Q input, the maps took 253 ms
with Astropy and 242 ms with Rastropy, below the 5% threshold for a clear
gain. The 283,225-spectrum jackknife script took **24.04 s vs. 1.09 s**
with the earlier build. [Compare the latest in-process results](catalogs.md#how-does-the-sdss-job-scale).

<details>
<summary>Run the 23-call local benchmark on generated data</summary>

**Chart 23 calls on your machine** from a clone with uv. The
[local benchmark](../../examples/benchmark_methods.py) uses small synthetic
inputs, checks selected outputs byte for byte and reports which
operations used Rust during warm-up.

```sh
uv run --locked --python 3.12 python -m examples.benchmark_methods
```

Open `benchmark-results/methods/methods.svg`. Two rows compare stable sorting of the same
65,536 names before and after shuffling. The catalog rows compare
5,120 measurements by name and by integer ID in two byte orders.
The last three rows show how reading a single missing value changes
the FITS path and how long writing the table takes. A dash means two stock
runs differed too much to report a reliable ratio.
[How the local benchmark works](../benchmarks.md#make-a-local-comparison)

</details>
