# How fast is reading a FITS keyword?

To select three matching exposures from **15 JWST files**, original
`fits.getval` calls took **44.48 ms**. The same calls with Rastropy took
**0.81 ms**. That is **55.13×** on a local copy of NIRSpec observation
006 from [JWST program 1128](https://www.stsci.edu/jwst-program-info/program/?program=1128).

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Each task uses 15 exposures. Against repeated Astropy getval calls, Rastropy rereading headers ran 28.15× for detector names, 55.13× for selection and 58.34× for grouping. With fixed files the ratios were 26.63×, 70.98× and 128.20×.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development369/compare.html)
and open it locally, or use [the checkout copy](compare.html).
[All intervals](REPORT.md) · [Files and measurement design](METHOD.md)
· [Scope limits and parity evidence](PROOF.md)

## What changes in the code?

Astropy opens the file, builds the primary header and looks up a
keyword. Rastropy [checks the header bytes](../../../rust/src/fits_getval.rs),
finds the first matching card and returns simple text directly. Numerical
and logical cards still use Astropy’s parser. Use the module lookup in
the block. An alias bound before entry keeps the original behavior.

```python
from astropy.io import fits
import rastropy as rt

# The 15 local paths from input.json in filename order
original = [fits.getval(p, "DETECTOR") for p in paths]

with rt.accelerate_fits_getval():
    reread = [fits.getval(p, "DETECTOR") for p in paths]

assert original == reread == ["NRS2"] * 15
```

For a **single keyword per exposure**, rereading took **0.300 ms**.
Maintaining a cache took **0.318 ms**, slightly longer. Use the default
when a script might edit its files between calls.

For **many lookups on the same files**, the optional fixed mode keeps
up to 64 validated headers until the block ends. Use this mode only if
the files, path resolution and read permissions stay unchanged. A metadata
check alone cannot detect every possible rewrite.

```python
from examples.jwst_exposure_groups import groups, select

# Read 78 keywords to select one setting, then 1,305 to form all groups.
selected = select(paths)
original_groups = groups(paths)

with rt.accelerate_fits_getval():
    assert select(paths) == selected
with rt.accelerate_fits_getval(assume_immutable=True):
    fixed_groups = groups(paths)

assert fixed_groups == original_groups
```

The [example functions](../../../examples/jwst_exposure_groups.py)
are inspired by the [STScI fixed-slit tutorial](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRSPEC/FSlit/JWPipeNB-NIRSpec-FS.ipynb).
The **selection** keeps NRS2 files matching filter F170LP, grating G235M
and slit S200A1. The **grouping** step looks up the program, configuration
and nod position of each file and finds all matching exposures. The 15
groups preserve input order. This excludes calibration and writing
association files.

## What if I already read each header once?

With unchanged inputs you can often save time in plain Astropy.
For these primary headers, stash the result of
`fits.getheader(p, do_not_scale_image_data=True)` and index that header
for each subsequent keyword. In the example, choose `read_once=True`.

```python
one_read = groups(paths, read_once=True)
assert one_read == original_groups == fixed_groups
```

<picture>
  <source media="(max-width: 640px)" srcset="once-mobile.svg">
  <img src="once.svg" alt="Against reading each Astropy header once, Rastropy rereading ran 28.59× for detector names, 12.83× for selection and 1.18× for grouping. Rastropy with fixed files ran 27.09×, 16.61× and 2.59×.">
</picture>

Grouping fell from **727.153 ms to 14.734 ms** with this Astropy-only
change. Rastropy took **12.466 ms** rereading and **5.673 ms** with fixed
files. The latter clears 100× against repeated `getval` calls, with a
95% interval of **128.05–128.50×**. Against the one-read baseline the
interval is **2.58–2.60×**. An algorithm that groups all configurations
in one pass might do even less work. We did not time that alternative.

## What was verified?

The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50609929971)
used one logical CPU. It matched all 2,745 named values and 15 missing
keys under each policy before timing. All **4,224 timed invocations**
matched the independently decoded results, with no warnings and restored
bindings. The 12 repeat intervals fell within the preregistered 5% bounds.
Ratios use paired rounds, so dividing the rounded medians can give a
slightly different number. The files were already on disk and checked
before timing. The scope opens and closes for each complete invocation.

The experiment covers a particular lookup pattern and observation. See
[the public notebook survey](../development368/README.md) for usage
evidence and [ten separate project runs](../../workflow-timings.md)
for a broader view. No frequency estimate for all astronomers follows
from this observation.

To check the charts from a repository checkout, use the
[measured revision](https://github.com/BowangLan/rastropy/commit/3467566e4a5d29b35a6be057c0caac86cad40c67)
in local history or omit `--git` in a shallow clone.

```bash
study=docs/benchmarks/development369
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
