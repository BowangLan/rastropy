# Read one FITS file or request each image separately?

**For the two JWST planes SCI and ERR, the fastest read used
`rt.accelerate_fits_getdata()`. For all five, `rt.accelerate_fits_open()`
won.** The two-plane task mapped 30 images from 15 files. The five-plane
task also decoded 15 unsigned quality images and mapped 30 variance images.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="For one, two and five images per JWST exposure, speedups over the corresponding Astropy call were 2.18×, 2.33× and 2.19× with open, and 11.45×, 13.58× and 3.07× with getdata.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development374/compare.html) ·
[All times, intervals and memory](REPORT.md) · [Inputs and method](METHOD.md) ·
[Correctness and gaps](PROOF.md) · [Run the Hubble example](../../scripts.md#read-both-detectors-in-one-open-file)

Open the saved HTML locally. Compare each method with the same Astropy
call, switch access patterns or compare the two Rastropy scopes for
`fits.open`. Expand any task for runnable code with the exact extensions
and options.

## The fastest time and the biggest ratio answer different questions

| 15 JWST exposures | Astropy open | Rastropy open | Astropy getdata | Rastropy getdata |
|---|---:|---:|---:|---:|
| SCI | 15.854 ms | 7.256 ms | 15.889 ms | **1.384 ms** |
| SCI and ERR | 19.436 ms | 8.375 ms | 35.144 ms | **2.588 ms** |
| All five planes | 35.267 ms | **16.169 ms** | 119.231 ms | 38.796 ms |

On the last row, separate reads improved **3.07×** over a slow baseline.
The **2.19×** improvement to opening once led to a shorter elapsed time.
Astropy walks through the preceding extensions on each ordinary
`getdata` call. The new image reader can locate unscaled planes directly,
but it delegates the DQ conversion to Astropy. A single `open` walks to
each extension once and gives the same file to the data reader.

```python
from astropy.io import fits
import rastropy as rt


def read_one_file_at_a_time(paths):
    arrays = []
    for path in paths:
        with fits.open(path) as hdus:
            arrays.extend(hdus[i].data for i in (1, 2))
    return arrays


def read_each_image(paths):
    return [fits.getdata(p, ext=i) for p in paths for i in (1, 2)]


# Use the same list of input paths in every call.
original_open = read_one_file_at_a_time(paths)
with rt.accelerate_fits_open():
    fast_open = read_one_file_at_a_time(paths)

original_getdata = read_each_image(paths)
with rt.accelerate_fits_getdata():
    fast_getdata = read_each_image(paths)
```

The [timed example](../../../examples/fits_open_images.py) supports both
patterns. The [open scope](../../../src/rastropy/_fits_open.py) changes two
internal reader methods. [Rust](../../../rust/src/fits_getheader/info.rs)
checks the structural fields of each eligible HDU before Astropy creates
its lazy image object. The [getdata scope](../../../src/rastropy/_fits_getdata.py)
changes the module function instead. It can skip constructing the HDU list.
Both use Astropy to access the pixels. One open can share a mapping among
disjoint planes, whereas separate calls have distinct mappings. Repeated
access to the same HDU in one list also returns its cached array and header.

## What if I change the access pattern?

The next figure compares **getdata with open within each library**.
Below 1× means separate calls took longer. In Hubble's six-plane case
the separate calls took 11.90 ms vs. 2.98 ms in Astropy. Under the
specialized scopes, they took 1.04 ms vs. 1.41 ms.

<picture>
  <source media="(max-width: 640px)" srcset="strategy-mobile.svg">
  <img src="strategy.svg" alt="Separate getdata vs. one open per file. For six Hubble planes the relative speeds were 0.25× with Astropy and 1.36× with Rastropy. For five JWST planes they were 0.30× and 0.42×.">
</picture>

## Will the general FITS scope work better?

**Yes for the M13 conversions here.** `accelerate_fits()` splits cards
and converts the unsigned 16-bit pixels in Rust. Both specialized scopes
use the original reader on those frames, adding some overhead. Converting
all five took 10.86 ms with stock `fits.open`, **7.16 ms** with the
general scope and 12.21 ms with the new lazy scope.

<picture>
  <source media="(max-width: 640px)" srcset="scopes-mobile.svg">
  <img src="scopes.svg" alt="Opening once with the general or lazy FITS scope. Relative speeds on five M13 images are 1.52× and 0.89×. Neither ratio qualified on the sum and write task.">
</picture>

## All 15 tasks

Compare **blue Astropy and red Rastropy** within each pair. Shorter bars
represent faster times. The scale resets for each task. Each time is a
median for the entire listed file set. Mapping can leave the pixel bytes
untouched until later. Only the two exports include writing a file.

<picture>
  <source media="(max-width: 640px)" srcset="hubble-mobile.svg">
  <img src="hubble.svg" alt="Horsehead and Hubble. Reading both WFC science detectors took 2.415 ms and 1.231 ms with open, or 3.633 ms and 0.502 ms with getdata.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="mission-mobile.svg">
  <img src="mission.svg" alt="JWST and TESS. Including an editable header on ten TESS images gave 1.97× with open and 4.43× with getdata.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="pixels-mobile.svg">
  <img src="pixels.svg" alt="Five pixel tasks. Copying ten TESS science arrays sped up by 1.09× and 1.17×. Cropping and writing a FITS cube sped up by 1.74× and 3.51×. Both specialized scopes slowed the M13 conversion.">
</picture>

## How much confidence should I put in this?

The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50626176609)
used one logical Xeon Platinum 8573C CPU, warm local files, Astropy
7.2.4 and [this release build](https://github.com/BowangLan/rastropy/tree/cca6ec303b5d3ecdd47054d07f867461a6f03b2f).
All 10,000 timed invocations matched [expected outputs](reference.json).
The verified sample covers 36,900 opens and 42,000 separate reads.
Of 75 independent repeat checks, 73 passed. On the M13 sum and write,
the upper bound for the general scope reached 1.056977 and the lower
bound for the lazy scope reached 0.949486. Seven of 150 pairwise
comparisons involve those workers. Dashes mark the withheld ratios.

The [preselected decision rule](METHOD.md#timing-and-uncertainty) found
13 faster tasks and one slowdown for each specialized scope relative to
its own Astropy call. On the remaining task, the open ratio was withheld
and the getdata result was inconclusive. None reached 100×. These related
tasks add no votes to the [ten-project comparison](../../workflow-timings.md).

## Check the publication

The [record verifier](verify.py) checks the source and record digests,
reference, wheel and workers, orders, dispatch and timings. It also
rejects 58 deliberately altered records per task. Run from the repository
root with the measured revision available locally for `--git`.

```bash
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development374
uv run --locked --no-sync python "$study/verify.py" --git
uv run --locked --no-sync python "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python "$study/charts.py" --check
node "$study/check_chart.mjs"
```

To also run all five code examples on every task, set `FITS_OPEN_IMAGES`
to the directory of [verified FITS inputs](METHOD.md#reproduce).

```bash
uv run --locked --no-sync python "$study/check_examples.py" "$FITS_OPEN_IMAGES"
```
