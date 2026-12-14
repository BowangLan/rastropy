# Global clipping on Astropy objects

The [installation example and domain](../../sigma-clip.md) describe the
opt-in scope. The public classes, imports, mask handling, axis branches and
summary methods remain Astropy's. The scoped loop performs repeated global
clipping in Rust. These results concern two Astropy calls and two downstream
analyses. They add **zero** qualifying project results to the
[ten-project ledger](../../workflow-replay/execution-status.json).

## Measurements

The corrected build matched all ten numerical gates with zero tolerance and
no warnings. Five cases passed the speed checks. The largest supported
gain was **3.22×** for clipped statistics on 100,000 generated samples.
At ten million samples the median speedup was **3.04×**. Neither Photutils
comparison passed the A/A screen. No lower confidence bound reached 100×.

| Input | Analysis | Astropy ms | Scoped ms | Ratio | 95% interval | A/A | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Horsehead | SigmaClip | 108.83 | 60.59 | 1.80× | 1.52–3.62 | 1.0456 | faster |
| Horsehead | SigmaClippedStats | 125.67 | 63.59 | 1.98× | 1.56–3.41 | 0.9558 | faster |
| Horsehead | Source detection | 113.08 | 73.89 | 1.53× | 1.28–1.78 | 1.0932 | inconclusive |
| Horsehead | Annuli | 43.91 | 39.97 | 1.10× | 0.74–1.29 | 1.1921 | inconclusive |
| 100k | SigmaClip | 15.60 | 7.19 | 2.17× | 1.83–2.67 | 0.9632 | faster |
| 100k | SigmaClippedStats | 24.82 | 7.71 | 3.22× | 2.98–3.31 | 0.9948 | faster |
| 1M | SigmaClip | 159.00 | 109.19 | 1.46× | 0.96–1.79 | 0.9411 | inconclusive |
| 1M | SigmaClippedStats | 279.82 | 109.81 | 2.55× | 2.21–2.90 | 1.0852 | inconclusive |
| 10M | SigmaClip | 4054.88 | 1371.21 | 2.96× | 2.56–3.15 | 0.9457 | inconclusive |
| 10M | SigmaClippedStats | 4255.05 | 1399.17 | 3.04× | 2.57–3.38 | 1.0434 | faster |

At ten million samples, peak RSS for the object call rose from
421.9 to 449.0 MiB. For clipped statistics it fell from
473.4 to 448.9 MiB. Each peak comes from one separate
worker and can vary between invocations.

[Interactive comparison](timings.html) · [Raw and recomputed metrics](AUDIT.json)
· [Initial run](raw/initial) · [Corrected run](raw/final)

The reported ratio divides the median Astropy time by the median scoped
time. Each candidate includes scope construction, entry, the public
analysis, materialization and exit. Imports, input generation, FITS decoding
and conversion to float64 precede timing. Both paths use the same prepared
input. The two class cases create a fresh object on every call. Setup
also creates the Photutils annuli once. There is no result reuse.

The [standard runner](../../../benchmarks/run.py) isolates each case,
pins it to CPU 0 and runs two warmups followed by nine seeded rounds in
shuffled order. Each round includes two unchanged Astropy calls and one
candidate. Bootstrap intervals use 2,000 paired resamples. An A/A median
ratio outside 0.95–1.05 disqualifies a result even when its interval
excludes parity. The effect must also exceed the greater of 5% and twice
the A/A deviation, and the interval must exclude 1. Peak RSS comes from a
separate worker for each implementation. It includes interpreter and setup
memory. Regression testing on other CPUs shared the machine and can
contribute contention. The intervals describe this run on one host.
Passing a numerical gate does not establish a speed gain.

The [workloads](../../../benchmarks/clipping.py) use an 893 × 891 pixel
[Astropy Horsehead image](https://github.com/astropy/astropy-data/blob/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images/HorseHead.fits).
The generated tiers model Gaussian sky samples with a positive impulse
every 73rd value and a random 2% detector mask hiding NaNs. Sample sizes
are 100,000, 1,000,000 and 10,000,000. These generated distributions
exercise the implementation at scale. They are not survey observations.

* `clip_object` uses the default median and standard deviation. The gate
  checks original and masked pixel bytes, both bounds and the iteration
  count. The observed image takes four passes.
* `clip_statistics` uses median and MAD. The gate includes the complete
  ordered population and final mean, median and sample standard deviation.
* `photutils_detection` calls [detect_threshold](https://photutils.readthedocs.io/en/stable/api/photutils.segmentation.detect_threshold.html)
  at three standard deviations, then [detect_sources](https://photutils.readthedocs.io/en/stable/api/photutils.segmentation.detect_sources.html)
  with at least five connected pixels. The threshold map, segmentation
  labels, 62 detections and clipping state match. One Rust call occurred
  during the candidate gate.
* `photutils_annuli` asks [ApertureStats](https://photutils.readthedocs.io/en/stable/api/photutils.aperture.ApertureStats.html)
  for the median, standard deviation and sum in 121 circular annuli with
  radii 12 and 24 pixels. Photutils 3.1.1 uses its own compiled path.
  No Astropy global clipping call occurred, so this measures scope overhead
  in an analysis that bypasses the optimization.

## Downstream checks

The [workflow mix](../../workflow-mix.md) combines the
[Astropy project paper](https://arxiv.org/abs/2206.14220), official
tutorials and public dependent projects. The working denominator gives
equal weight to each complete project recipe. These additional checks use
[unmodified public methods](consumers.py) on [hash-pinned files](downstream-inputs.json).

* [Lightkurve 2.6.0](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.LightCurve.remove_outliers.html)
  read all [17 Kepler-69 quarters](../development209/raw/kepler69-acquisition209/result.json).
  The input flux was a byte-swapped float32 masked quantity in electrons
  per second. All 17 calls delegated. [Observations](raw/lightkurve.json)
  match for the removed mask, selected column data, times and unchanged
  input snapshots. The calls removed 324 of 65,031 cadences. A separate
  [import warning](raw/lightkurve.log) concerns the optional PRF module.
* [CCDProc 2.5.1](https://ccdproc.readthedocs.io/en/latest/api/ccdproc.Combiner.html)
  combined 256 × 256 pixel regions from six bias images in the
  [example-cryo-LFC data](https://doi.org/10.5281/zenodo.3254683).
  Its default axis-zero clipping never enters the global hook.
  [Data, rejection mask, output image, uncertainty, mask and unit](raw/ccdproc.json)
  match in the recorded fields.

The two checks compare selected observations, including warning categories
and messages during the calls. They do not replay entire notebooks, inspect
every metadata field or measure throughput. These distinctions matter for
the 100× objective. Even eliminating a stage completely can reach 100×
only when all unchanged work accounts for at most 1% of original time,
assuming sequential execution with no other changes.

## A failing input that changed the implementation

The [initial build](initial-sources.tar.gz) matched the benchmark fixtures.
It failed the [wider differential check](raw/first-differential.log) at
index 4,192 on a byte-swapped, 16,384-element lognormal sample. After the
first pass 15,973 values survived. On the next pass the selected values
still matched, but the lower and upper bounds differed by two and one
binary64 steps respectively. The [diagnostic scan](raw/scan.log) retained
this mismatch. A [conversion-block probe](block_probe.py) matched NumPy's mean and
standard deviation on [140 samples](raw/block-probe.json). The corresponding contiguous-native
standard deviations differed in 24 of those samples.

The [corrected build](final-sources.tar.gz) reduces byte-swapped data in
8,192-element blocks on every pass, including the squared deviations. It
preserves the original tree for native-endian inputs. The two records
contain the same benchmark data. Neither run measures the changed route
directly because FITS pixels are converted to native float64 before timing.
The [dedicated regression](../../../tests/test_sigma_scope.py) checks a
compact reproducible counterexample and lengths around conversion boundaries.

The [additional differential script](differential.py) runs all reference
calls before enabling acceleration. It enumerates all 256 ordered length-8
sequences over −1 and +1, four center/scale combinations, two iteration
limits and two output modes at one pair of asymmetric thresholds.
Of 4,096 comparisons, 2,392 executed Rust. The remainder verified fallback.
A further 4,096 seeded comparisons cover dynamic range, skewness, near
cancellation, byte order, negative strides, masks, signed zero and ties.
All 8,192 matched. The [installed wheel](raw/wheel-differential.json)
and [staged package](raw/corrected-differential.json) produced the same
observation digest with 4,998 native and 3,194 delegated calls. This is
finite enumeration plus empirical evidence. The [proof obligations](../../sigma-clip.md#correctness-argument-and-remaining-obligations)
still apply outside this set.

## Verification

The [corrected integrated run](raw/full-corrected.log) passed 9,704 tests
and 389 subtests with 11 warnings. The [initial integrated run](raw/full-final.log)
predates the byte-order correction. The [Rust suite](raw/corrected-build.log)
passed 131 tests and strict Clippy. The corrected binary passed the
[960 MAD checks and 481 scope checks](raw/admitFix.log) in an isolated
package directory before installation. The [distribution build](raw/final-dist.log)
verified 87 source files. All 48 wheel package files matched the working
tree, including the release extension. The wheel targets CPython 3.12 on
manylinux x86-64 with glibc 2.38 or later. This is a development build
using the existing 0.13.0 metadata. Use the hashes in [SHA256SUMS](SHA256SUMS)
to identify the build.

A [wheel test attempt](raw/final-wheel-tests.log) produced 724 setup errors
because a MAD fixture required imports from a checkout's `src` path. The
fixture now accepts an explicitly pinned package root and native SHA-256.
The source default and the tested binary and libm pair checks still apply.
The [installed wheel run](raw/wheel-verified.log) passed all 2,185 checks
with the pins. A wrong-digest control was rejected. The integrated run had
already started when the fixture changed, so the [1,441 affected checkout
checks](raw/checkout-verified.log) were run again with the final fixture.
These counts overlap. The chart data and mode switching were checked in
JavaScript. Browser layout was not inspected because this host could not
start a sandboxed browser.

An [early test run](raw/scope2.log) expected the Rust validation error for
a byte-swapped array passed directly to a private native function.
PyO3 rejects it earlier with a TypeError. The corrected test distinguishes
that case from alignment and contiguity failures. The public path converts
the storage before calling the binding. The initial [ambient-state runs](raw/ambient.log)
and [separate flag test](raw/ambient2.log) retain failures. The former
captured two differing cache keys for equal sky-coordinate outputs. The
coordinate test now checks ordinary transformations against observed full
keys, plus a separate controlled pair that must hit under identical keys.
The time-series test restores a genuine nonzero history image and checks
all bytes before and after each guard. No production cache keys or
floating-point state checks were removed. The host's earlier variation
in x87 history is still a reproducibility limitation.

[verify.py](verify.py) imports neither Rastropy nor the timing runner.
It checks both source snapshots, wheel package sources and binary, output
descriptors and checksums, timing journals, sample order, memory
worker identities, paired intervals and decisions. The [image outputs](image-outputs.tar.gz)
contain the complete measured arrays. For the large generated tiers the
verifier recomputes all numeric payloads from seed 20261206 with NumPy,
including NPY headers, and compares the recorded hashes. [Negative tests](test_verify.py)
check that altered observations, timing labels and summaries fail.
Receipts cannot prove that every timed invocation has the same state as
the separate gated call.

## Reproduce

Use CPython 3.12 on Linux x86-64 with a Rust toolchain and uv. From the
repository root run the following commands with a fresh output path.
The archived source distribution contains the library. The benchmark
harness and lockfile are also in `final-sources.tar.gz`.

```bash
D=docs/benchmarks/development213
B=$(mktemp -d)
uv sync --locked
uv run --locked maturin develop --release --locked
uv run --locked --no-sync pytest -q tests/test_sigma_scope.py "$D/test_verify.py"
uv run --locked --no-sync python -B "$D/differential.py"
uv run --locked --no-sync python -B "$D/verify.py" > "$B/audit.json"
diff "$D/AUDIT.json" "$B/audit.json"
(cd "$D" && sha256sum -c SHA256SUMS)
uv pip install --no-deps --target "$B/extra" photutils==3.1.1
export PYTHONPATH="$B/extra"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0
curl -fL https://raw.githubusercontent.com/astropy/astropy-data/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images/HorseHead.fits -o "$B/HorseHead.fits"
echo "c4bcc0bccbadf1488e4e361c0d8f04255dc344ff401fd4827139b3354eafe863  $B/HorseHead.fits" | sha256sum -c -
for tier in observed medium large super; do
  args=(--tier "$tier" --cases clip_object clip_statistics)
  if [ "$tier" = observed ]; then
    args=(--tier medium --image-fits "$B/HorseHead.fits" --cases clip_object clip_statistics photutils_detection photutils_annuli)
  fi
  taskset -c 0 uv run --locked --no-sync python -B -m benchmarks.run \
    "${args[@]}" --repeats 9 --warmups 2 --memory --max-memory-mib 3072 \
    --timeout 1200 --output "$B/$tier.json" --events-dir "$B/events-$tier" \
    --parity-artifacts-dir "$B/arrays-$tier"
done
```

Replace CPU 0 with an available core if necessary. The memory estimate
is a preflight check. Use `consumers.py lightkurve PATH` or
`consumers.py ccdproc PATH` with the corresponding version installed,
pointing at the directory of verified FITS files. An additional site-packages
directory can be appended with `--extra PATH`.
