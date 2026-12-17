# CCDProc noise and mask measurements

[Paired results](REPORT.md) · [Interactive chart](results.html) ·
[Input and timing protocol](METHOD.md) · [Proof obligations](PROOF.md) ·
[API example](../../ccdproc-spatial.md#estimating-detector-noise)

## What changed

The [measured build](https://github.com/BowangLan/rastropy/commit/9c42cbefb6ba90a27dfed5aeaad09464321efd3b)
adds two Rust operations inside `accelerate_ccdproc()`. One computes
standard deviations from detector gain, read noise and pixel counts.
The second thresholds the residual from an existing spatial median,
expands the detection mask and optionally replaces flagged pixels. It
uses a counter per column for growth. CCDProc retains unit validation,
log messages, metadata, CCDData copies and mask merging.

The selected [CCDProc guide](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
ran in **25.54 ms** versus **90.74 ms** with stock dependencies.
Across 32 paired rounds its median ratio was **3.550×** (95% interval
3.495–3.583). This includes both cosmic ray methods. The earlier
[build](https://github.com/BowangLan/rastropy/tree/be2e3f8a663e0480b674f8917a0689b93b27e9a1)
already accelerated the median and several uncertainty operations.
The guide change against that build was inconclusive at 0.995×
(0.960–1.002). The project remains below 100×.

## Measured Palomar exposure

The [source observation](https://zenodo.org/records/3254683) comes
from the Large Format Camera on the Palomar 200-inch telescope. Each
cut includes the overscan. These measurements start with pixels in
memory, include the original reduction observer and exclude downloading
and opening FITS. They have no extra vote in the [project mix](../../workflow-mix.md).

* **Medium** covered 278,528 pixels. The complete reduction ran 37.376×
  as fast as stock. The previous/current ratio was 0.997×, inconclusive.
  Estimating noise alone with both scopes opened and closed for each
  call was **slower** at 3.171 ms versus 2.233 ms (0.705×).
* **Large** covered 2,408,448 pixels. The full reduction was 56.535×
  stock and 1.063× the previous build (1.053–1.073). The two stock
  processes disagreed on the isolated noise calculation. Its stock
  control interval was 0.919–0.956, outside the required 0.95–1.05.
  No speed verdict for that operation.
* **Super** used the complete 8,586,240-pixel frame. Stock took
  29.123 s and the current build took 0.634 s. The paired reduction
  ratio was 46.009× (45.830–46.116) and the gain against the previous
  build was 1.075× (1.056–1.089). Isolated noise estimation measured
  1.122× stock (1.110–1.129). The current worker peaked at 1,132.9 MiB
  versus 1,129.7 MiB for stock, including observations.

The [public jobs](https://github.com/BowangLan/rastropy/actions/runs/50137042883)
ran independently per size. Do not divide times across sizes or hosts.
Use the within-round comparisons. The [raw records](pins.json) retain
SHA-256 identities for each canonical job envelope. The guide wheel
was also downloaded and verified against the public artifact checksum
and the extension digest in the guide record. The reported local Python
tests used that CPython 3.12 release wheel.

| Verified file | SHA-256 |
|---|---|
| [Guide job artifact](https://github.com/BowangLan/rastropy/actions/runs/50137042883/artifacts/17155507623) | `e793d23495c767eaa95db3a2547682385b629c15d41331b47f7fb6a3e573a87c` |
| Wheel inside the artifact | `21a6209138cfced2ad6d53703b431b820679c622c3a05214277cf16dfda0410f` |
| Installed native extension | `a5aed1f13a5d66a310e16700c2faa72a4f4b0d8a5f54b790e6f6081a2e509d2d` |

GitHub artifacts expire. The source and build commands remain in Git.

## Separate scope lifetime diagnostic

After observing the medium regression, [reuse.py](reuse.py) compared
eight calls with both scopes opened per call and once around all eight.
The same warmed interpreter ran two stock controls with the original
bindings and both scoped arms in a balanced order. Each arm retains
all eight output objects until the timed block ends. This changes memory
lifetime relative to the main experiment. One warmup and 32 paired rounds
gave 1,056 exact matches to the public medium noise observations. This
local diagnostic uses the same wheel, scientific source and input as
the measured checkout. It is exploratory and outside the timing protocol.

The medians per image were 3.509 and 3.277 ms for the two controls,
6.264 ms for per-call scopes and 3.862 ms for shared scopes. The paired
per-call/shared ratio was 1.701× (1.485–1.837), but the stock/control
interval was 0.907–1.116. **All speed comparisons in this diagnostic
are inconclusive.** Keep the [original run](reuse.json) including all
rounds. For a single medium noise estimate, the controlled evidence
favors stock CCDProc.

## What was checked

The four public jobs compare all 1,120 calls, including warmup, with
their first stock output. All 396 guide calls matched 62 observations
and the warning record. The detector reductions compare eight products
and isolated deviations compare three. The verifier checks the 25
recorded source identities, locked dependencies, schedule, timing fields,
worker peak memory, output hashes, dispatch counts and 40 deliberate
record corruptions. It checks historical reduction fingerprints and a
complete stock guide CPU profile. Correctness comparisons within each
job are exact. Cross-host guide equality is not assumed.

The installed release passed **1,229 targeted tests**. A new test spans
all 256 admitted exponents with 32,768 pixels and checks both sides of
power-of-two boundaries. Separate tests exercise stale aliases, binding
changes during use and exception unwinding.
The upstream test observer captured **1,045 passes and three warnings**
in each of two separate processes. The stock and scoped JSON files matched
the previous study's respective [stock](../development287/up-stock.json)
and [scoped](../development287/up-scoped.json) records byte for byte.
That observer tracks the existing scopes. The new tests and warmup
traces separately require the new native operations.

## Verify from a full checkout

Use a Python 3.12 environment with the project dependencies. These
checks run without a FITS download. Omit `--git` in a shallow checkout.

```sh
study=docs/benchmarks/development306
export PYTHONPATH="$PWD/src:$PWD"
uv sync --locked --python 3.12
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -m checks.workflow_notes
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
node "$study/check_chart.mjs"
```

Use the pinned CCDProc consumer for differential and upstream tests.
The full boundary run compares sizes one pixel below, at and above
both admission limits. Omit `--include-large` to skip the memory-intensive
upper boundary.

```sh
profile=docs/benchmarks/development267/consumer
out=$(mktemp -d)
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl" SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
uv run --locked --no-sync --project "$profile" python -B "$study/boundaries.py" --include-large
uv run --locked --no-sync --project "$profile" --with pytest==9.2.0 python -B -m pytest -q \
    tests/test_ccdproc_*.py tests/test_native_buffers.py tests/test_spatial_palette.py
for arm in stock scoped
do
    uv run --locked --no-sync --project "$profile" --with pytest==9.2.0 \
        python -B docs/benchmarks/development287/upstream.py "$arm" "$out/$arm.json"
    cmp "$out/$arm.json" "docs/benchmarks/development287/up-$arm.json"
done
```

See [the reproduction instructions](METHOD.md#reproduce) for new
measurements at the timed revision. Run the following from the reporting
checkout against the directory of fresh unwrapped records with the
same benchmark sources. The diagnostic accepts an already extracted
`LFC_FRAME` and a fresh output path.

```sh
uv run --locked --no-sync python -B "$study/verify.py" --records "$out/records"
uv run --locked --no-sync python -B "$study/analysis.py" --records "$out/records"
taskset -c 0 "$profile/.venv/bin/python" -B "$study/reuse.py" --measure "$LFC_FRAME" "$out/reuse.json"
```
