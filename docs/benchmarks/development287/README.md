# Repeated detector levels in CCD calibration

[Use with Astropy](../../ccdproc-spatial.md#images-with-repeated-pixel-values)
· [Confirmed results](REPORT.md) · [Initial results](INITIAL.md)
· [Interactive comparison](results.html) · [Method](METHOD.md)
· [Parity and limits](PROOF.md)

Many pixels in a digitized exposure can share an intensity. The new
Rust path for `ccdproc.median_filter` and `ccdproc.cosmicray_median`
maintains sliding histograms of ordered codes. It counts the original
samples, including ties and repeated positions at reflected edges.
If the middle code represents multiple possible values, Rust finds the
exact middle element of the original window. Continuously varying
images can still use the existing rank filter.

## What changed

On the full 8.59-million-pixel Palomar exposure, the confirmed build
reduced median time for deviation estimation, gain correction, cosmic-ray
cleaning, overscan removal and trimming from **29.17 s to 680 ms**.
The previous Rastropy build took 850 ms in the same comparison. Reading
the FITS file is outside the timer. The two stock processes passed the
stability check in all ten comparisons in each public series.

| Palomar cut | Reduction vs stock | Reduction vs previous build | 15 × 15 median alone vs stock |
|---|---:|---:|---:|
| Medium | 37.466× [37.234, 37.645] | 1.308× [1.297, 1.322] | 106.113× [105.647, 107.250] |
| Large | 53.497× [52.708, 54.288] | 1.378× [1.365, 1.395] | 127.543× [124.248, 128.713] |
| Super | 42.865× [42.131, 43.693] | 1.240× [1.227, 1.280] | 121.428× [119.682, 122.220] |

These are median paired ratios with 95% bootstrap intervals. Only the
isolated 15 × 15 filter cleared 100×. The reductions use an 11 × 11
filter, which measured 65.010× to 77.555× on its own. In the two
public studies, all 1,728 observed calls matched the stock outputs
on their respective runners, including warmups. All detector observations
agreed across builds and machines.

The [CCDProc guide](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
uses a small continuous image. Both optimized builds used one ordinary
Rust rank filter and five accelerated uncertainty operations. Three
other propagation calls used Astropy. The [workflow assessment](../../workflow-mix.md)
counts the original guide once. Detector cuts and individual median
calls cannot qualify another project.

On the confirmed run the guide took 106.29 ms with stock CCDProc and
30.26 ms with both scopes. The median paired speedup was **3.513×**
(95% interval 3.487–3.531). The comparison with the previous release
was inconclusive at 1.000× (0.996–1.005), as expected for an input
that never uses a histogram. The stock control measured 0.998×
(0.997–1.000). The initial run also showed an inconclusive change
from the previous release, 1.006× (0.995–1.020), while measuring
3.683× (3.656–3.724) against stock.

## When stock results differ across hosts

On each runner all 396 guide calls agreed on 62 observations and the
warning record. Across hosts, even the stock processes differed on
seven data arrays and three uncertainty arrays. The initial AMD EPYC
9V45 runner matched the entire `000` profile from an earlier
[stock-only experiment](../development284/reference.json). The
confirmation on an AMD EPYC 7763 matched `111`. The [verifier](verify.py)
requires the complete profile for each run, preventing per-array
substitution between profiles.

The [earlier experiment](../development284/README.md#equality-on-one-machine-and-variation-between-machines)
varied NumPy and SciPy dispatch on one machine. In that experiment,
differences began at the fitted overscan subtraction and reached at
most 4.44 × 10⁻¹⁵ in absolute value. Masks and recorded state agreed.
This comparison establishes the existence of both stock results.
The exact instruction choices on these two runners are unknown.

## Public records

The [initial build](https://github.com/BowangLan/rastropy/tree/fdaba74aeccf3e7a1849c90824b923335546b5c7)
and [corrected build](https://github.com/BowangLan/rastropy/tree/921217ec3d5f6f1552f937dec787c952e6bc4912)
each compare to [a652d33](https://github.com/BowangLan/rastropy/tree/a652d3306e416748dc41821b02c20bf025d2ce24)
and two independent stock processes. The [confirmation](REPLAY.md)
follows a change to when the Python wrapper counts successful calls.
The measured Rust source and input files are identical in both studies.
Read timings only within a single job. The 15 × 15 diagnostic uses a
larger filter than the cosmic-ray calculation in the full reductions.
The timing harness uses float64 ADU values. The separate fourteen-image
test below uses the original uint16 samples.

| Case | First job | First data | Confirmation job | Confirmation data |
|---|---|---|---|---|
| guide | [Run](https://github.com/BowangLan/rastropy/actions/runs/49837011700/job/153560045822) | [initial-guide.json](initial-guide.json) | [Run](https://github.com/BowangLan/rastropy/actions/runs/49839808229/job/153570073931) | [guide.json](guide.json) |
| medium | [Run](https://github.com/BowangLan/rastropy/actions/runs/49837011700/job/153560045528) | [initial-medium.json](initial-medium.json) | [Run](https://github.com/BowangLan/rastropy/actions/runs/49839808229/job/153570073120) | [medium.json](medium.json) |
| large | [Run](https://github.com/BowangLan/rastropy/actions/runs/49837011700/job/153560044934) | [initial-large.json](initial-large.json) | [Run](https://github.com/BowangLan/rastropy/actions/runs/49839808229/job/153570073869) | [large.json](large.json) |
| super | [Run](https://github.com/BowangLan/rastropy/actions/runs/49837011700/job/153560045583) | [initial-super.json](initial-super.json) | [Run](https://github.com/BowangLan/rastropy/actions/runs/49839808229/job/153570074108) | [super.json](super.json) |

## Independent checks

* [Stock](detectors-stock.json) and [scoped](detectors-scoped.json) public
  11 × 11 filters on all fourteen [Palomar LFC exposures](https://doi.org/10.5281/zenodo.3254683)
  agreed across 120,207,360 output pixels by SHA-256. Each input used
  the original unsigned 16-bit samples, ADU units and three header values
  in a CCDData dictionary. Both runs matched on recorded metadata,
  layout, warnings and input preservation. The histogram handled six
  bias frames without any ambiguous medians and both VV 124 exposures
  with 297,450 and 30,529 exact window selections. All six flats used the
  earlier rank filter. These are untimed tests and include no claim
  of scientific suitability for flat-field or bias correction.
* [Pixel limits](boundaries.json) compare the scoped implementation
  with stock on full arrays of 16,777,215, 16,777,216 and 16,777,217
  pixels. The first two used the new path. The last delegated.
* Seven installed modules from Astropy and CCDProc passed 1,045 tests
  in each of the [stock](up-stock.json) and [scoped](up-scoped.json)
  processes. Ordered outcomes and three warning records matched.
  The upstream tests used four ordinary native medians and no
  histogram medians. Positive dispatch has separate [SciPy](../../../tests/test_spatial_palette.py)
  and [CCDProc](../../../tests/test_ccdproc_median.py) coverage.
* The [solver](prove.py) checks selected rank and index properties.
  It gives no whole-program proof. See [remaining obligations](PROOF.md)
  before relying on observable equivalence beyond these tests.

## Reproduce

Use uv on Linux x86-64 with AVX2, Rust, a C compiler and Node.js. From
the repository root, validate the archived evidence without survey data.

```sh
study=docs/benchmarks/development287
profile=docs/benchmarks/development267/consumer
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD"
uv run --no-sync --locked python -B "$study/verify.py"
uv run --no-sync --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --no-sync --locked python -B "$study/analysis.py" --initial | cmp - "$study/INITIAL.md"
uv run --no-sync --locked python -B "$study/check_replay.py"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

To replay local tests against the installed libraries in separate processes,
continue in the same shell. The pixel limit cases require several hundred
MiB of free memory. Use the [timing protocol](METHOD.md#repeat) at each
measured revision to repeat the four-arm performance comparison.

```sh
out=$(mktemp -d)
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl" SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
uv run --no-sync --locked --project "$profile" python -B "$study/boundaries.py" | cmp - "$study/boundaries.json"
uv run --locked --no-sync --project "$profile" --with pytest==9.2.0 python -B -m pytest -q \
    tests/test_ccdproc_median.py tests/test_spatial_palette.py tests/test_native_buffers.py
for arm in stock scoped
do
    uv run --locked --no-sync --project "$profile" --with pytest==9.2.0 \
        python -B "$study/upstream.py" "$arm" "$out/up-$arm.json"
    cmp "$out/up-$arm.json" "$study/up-$arm.json"
done
```

The [archive reader](../development236/inputs.py) extracts the fourteen
detectors and checks them against the [image manifest](../development236/inputs.json).
Continue in the same shell to compare the full detector set.

```sh
curl -fLsS --retry 2 'https://zenodo.org/records/3254683/files/example-cryo-LFC.tar.bz2?download=1' -o "$out/lfc.tar.bz2"
uv run --locked --no-sync python -B docs/benchmarks/development236/inputs.py "$out/lfc.tar.bz2"
for arm in stock scoped
do
    uv run --locked --no-sync --project "$profile" python -B "$study/detectors.py" "$arm" "$out/detectors-$arm.json"
    cmp "$out/detectors-$arm.json" "$study/detectors-$arm.json"
done
```

## Measure on another host

We used a clean local clone of `921217e` to test the shorter replay below.
The [local guide and medium report](local/REPORT.md) passed the
observation checks on all 600 calls including warmups. All four stock
control intervals extended beyond [0.95, 1.05]. These measurements are
inconclusive and kept separate from the public jobs. To check the
reporter without building either wheel, run this after the archive checks.

```sh
uv run --locked --no-sync python -B "$study/summarize.py" "$study/local" | cmp - "$study/local/REPORT.md"
```

From a full clone containing these reports, run the following in a fresh
shell. It builds both release wheels in a separate checkout of the
confirmed revision. The guide and medium exposure give a shorter run.
Include `large super` in the loop for the remaining sizes. The full
detector took tens of minutes on the public runners. An existing verified
`ccd.043.0.fits` can be supplied as an absolute path in `LFC_FRAME`.

```sh
set -eu
study=docs/benchmarks/development287
out=$(mktemp -d)
git clone -q --local . "$out/test"
(
    cd "$out/test"
    git checkout -q --detach 921217ec3d5f6f1552f937dec787c952e6bc4912
    for tier in guide medium
    do
        bash "$study/measure.sh" "$out/results" "$tier"
    done
)
PYTHONPATH="$PWD" "$out/test/.venv/bin/python" -B "$study/summarize.py" "$out/results/records" > "$out/results/records/report.md"
cat "$out/results/records/report.md"
```

The [local report](summarize.py) accepts any subset of complete tier
files in one directory. It checks the input, versions, scientific source
hashes, balanced schedule, worker isolation settings, dispatch, peak memory
and output hashes. Every invocation must agree with the local stock record.
The detector results must also match the archives. A guide result must
match one complete stock CPU profile. An unfamiliar stock profile needs
independent investigation before this reporter can interpret the run.
These checks test consistency of locally generated files. They cannot
authenticate the computer, clock, build or measurements.
