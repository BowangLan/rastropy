# Transit searches on Kepler-69 and scaled light curves

The installed wheel reproduced the recorded state, text, numerical arrays
and nine plots of [Lightkurve's Kepler-69 notebook](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
in every paired comparison. The full process took **76.10 s
with Astropy and 48.33 s with Rastropy** at the median. The
observed 1.57× ratio is inconclusive for a speed claim. The
two Astropy controls themselves differed by 6.9%
at the median. No complete workflow qualifies for 100× here.

[Interactive results](timings.html) · [Recomputed results](AUDIT.json) ·
[Methods and reproduction](METHOD.md) · [Arithmetic and limits](PRUNING.md) ·
[Raw records](raw/) · [File checksums](SHA256SUMS)

## What changed

The [Rust kernel](../../../rust/src/bls.rs) now handles both depth
signal-to-noise and likelihood. It stores weighted flux and weight
together, skips windows with a conservative bound and distributes whole
trial periods across cores. It retains sample order, the reference's
forward padding, strict first-maximum selection and the seven independent
result arrays. The public object is still Astropy's. Existing imports
and prebound methods work inside the opt-in scope.

```python
from astropy.timeseries import BoxLeastSquares
from rastropy import accelerate_transit_search

search = BoxLeastSquares(t, flux, dy).power
with accelerate_transit_search(workers=3) as scope:
    results = search(periods, durations, objective="snr")
print(scope.accepted, scope.declined, scope.last_workers, scope.restored)
```

Omit the worker argument for automatic selection or use one for a serial
run. The scope temporarily wraps a private function on the main thread.
The [supported domain](../../transit-search.md) includes the precise
array, magnitude, version and worker bounds. Unsupported inputs go to
Astropy. Model construction, public units, validation and error handling
continue to use the reference implementation.

## Complete offline notebook

The staggered launch order used one warmup block and five measured blocks.
Each block ran two fresh Astropy processes and one fresh candidate.
All 12 comparisons passed across the 18 processes, with 17 original code
cells, 15,836 numerical array references and 17 object array references
per role. Inputs came from the saved MAST table and 17 Kepler FITS files.
The offline replacements, recorded state and limits are specified in
[the replay method](METHOD.md#offline-kepler-69-notebook).

| Clock | Astropy s | Control s | Rastropy s | Ratio | Paired 95% interval | A/A | A/A interval |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fresh process | 76.104 | 81.756 | 48.334 | 1.575× | 1.506–1.656 | 0.931 | 0.894–0.967 |
| 17 cell executions | 59.801 | 64.554 | 31.499 | 1.899× | 1.765–2.023 | 0.926 | 0.888–0.988 |
| Search cells 15 and 32 | 38.365 | 42.148 | 8.336 | 4.602× | 4.377–4.686 | 0.910 | 0.870–1.000 |

The three clocks overlap. These ratios must not be multiplied. Holding
the other measured work in each Astropy run fixed, removing both search
cells entirely would yield a median ratio of at most
**2.71×** across cell
execution or **2.01×**
across the instrumented fresh process. This conditional calculation shows
how much time remains in data preparation, light-curve handling, plotting,
capture and startup. It is specific to this recipe and observation policy.

## Kepler-69 numerical calls

The first call uses 64,706 samples and 10,000 periods between 1 and 20
days. Removing the first transit leaves 63,797 samples for a second search
over 1 to 300 days. Peaks are **13.721772 d** and **242.466647 d**.
Each call uses the original six durations. The [prepared input and
reference arrays](prepared.tar.gz) and [grid comparison](raw/grids.json)
retain all seven fields at every period. Both worker counts matched all
140,000 reference field values.

The [worker experiment](scaling.py) uses the prepared numerical interface.
Each role executes both grids in the original order. Scope setup is
inside the candidate clock. Input preparation, output verification,
plotting and other notebook work are outside. Each role has the same
three-CPU affinity. We requested three OpenMP threads for the comparison.
The [raw CPU and wall times](raw/scaling/samples.jsonl) expose actual use.
There are two Astropy roles, a single-worker Rust role and a three-worker
Rust role, with five measured paired rounds after warmup. The combined
row sums both searches within each round before computing medians.

| Grid | Astropy s | Rust 1 s | Rust 3 s | A / Rust 1 | A / Rust 3 | Rust 1 / Rust 3 | A/A |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1–20 d | 7.672 | 2.002 | 0.939 | 3.83× (2.200–4.418) | 8.17× (6.898–12.039) | 2.13× (1.635–4.454) | 1.00× (0.933–1.240) |
| 1–300 d | 26.397 | 4.652 | 1.761 | 5.67× (4.143–5.992) | 14.99× (8.697–17.299) | 2.64× (1.587–3.988) | 1.01× (0.879–1.102) |
| Both | 34.223 | 6.610 | 2.700 | 5.18× (3.409–5.482) | 12.68× (8.832–15.766) | 2.45× (1.704–4.152) | 1.01× (0.908–1.133) |

Parentheses give paired 95% intervals. These measurements are diagnostic.
All three A/A intervals extend beyond ±5%. The earlier single-pass
comparison with the previous binary is retained for regression analysis only.

## Scaled public searches

These seeded generated light curves have cadence gaps, varying uncertainties
and an injected periodic dip. Both objectives use identical inputs. The
one-worker comparison includes the prebound public call and materialization
of every result field, plus scope construction, entry and restoration for the
candidate. The medium confirmation was scheduled separately after observing
control variation. All completed measurements of the corrected binary appear
below. Five rounds were used for large and super, nine for the initial
medium run, and 31 for the medium confirmation.

| Samples × trials | Objective | Astropy s | Rastropy s | Ratio | Paired 95% interval | A/A | A/A interval | Peak MiB A / R | Point screen verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 100k × 256 | likelihood | 0.7872 | 0.1468 | 5.362× | 4.599–6.172 | 1.020 | 0.942–1.192 | 144 / 148 | faster |
| 100k × 256 | snr | 1.1867 | 0.1619 | 7.329× | 6.912–8.139 | 1.064 | 0.813–1.149 | 144 / 148 | inconclusive |
| 100k × 256 repeat | likelihood | 0.7465 | 0.1448 | 5.154× | 4.863–5.582 | 1.027 | 0.984–1.089 | 144 / 149 | faster |
| 100k × 256 repeat | snr | 1.0801 | 0.1398 | 7.723× | 7.004–8.254 | 0.965 | 0.929–1.021 | 144 / 148 | faster |
| 1M × 1,024 | likelihood | 13.2892 | 5.2566 | 2.528× | 2.461–2.820 | 0.955 | 0.918–1.067 | 186 / 228 | faster |
| 1M × 1,024 | snr | 14.8003 | 5.4359 | 2.723× | 2.533–3.255 | 1.001 | 0.974–1.108 | 185 / 228 | faster |
| 2M × 4,096 | likelihood | 101.6803 | 39.8472 | 2.552× | 2.176–2.779 | 1.029 | 0.982–1.061 | 232 / 316 | faster |
| 2M × 4,096 | snr | 108.8110 | 41.1567 | 2.644× | 2.384–2.729 | 1.027 | 0.957–1.031 | 232 / 316 | faster |

The verdict applies the [matrix rule](METHOD.md#interpreting-uncertainty)
to the A/A point estimate, effect size and speed interval. The separate
A/A interval column shows whether the stronger full-interval criterion
holds. Only the two-million-sample SNR row passed that stronger check.
Maximum input size was 8.192 billion sample-period pairs per search.
An RSS increase can accompany a speedup because Rust copies inputs before
releasing Python and keeps separate working buffers. The [independent
reader](verify.py) checks complete array hashes and independently recalculates
every window at seven selected trial periods for each grid.

## Validation and limits

- The first integrated run recorded a strict x87 metadata mismatch outside
  the transit code. [The failure and reference-only controls](STATE.md)
  document the unresolved behavior with arbitrary incoming metadata.
  After explicitly setting the initial test environment the [full Python
  suite](raw/full.log) passed 10,417 tests and
  389 subtests. [Installed wheel subset](raw/wheel-recheck.log)
  passed 3,099 tests. [Rust suite](raw/rust.log) passed
  134 tests. [Focused transit tests](raw/transit.log) passed 285.
- The [upstream suite](upstream.py) passed all 56 installed Astropy BLS
  tests in both modes. The candidate took 14 likelihood and three SNR
  calls in Rust. Twenty-eight hook calls delegated to Astropy. Public
  differential tests check output bytes and ownership, absolute time, units,
  views, repeated periods, `autopower`, model predictions, transit masks,
  follow-up statistics, mutation isolation, exception types and arguments,
  binding restoration, thread and context behavior.
- In the [seeded stress sweep](raw/differential.json), 1,995 grids per
  objective (32,236 trials each) matched byte for byte. The native kernel
  declined 21 further grids per objective. No comparison was made against
  potentially uninitialized no-model fields. The [finite-domain test](PRUNING.md#an-exhaustive-finite-family)
  separately exercises 4,374 searches per implementation.
- A [rejected earlier build](rejected/) chose the wrong phase when an
  incumbent SNR squared rounded to a subnormal. The measurement campaign
  was stopped and repeated on the corrected build. The older timing records
  are excluded. [Failure, proof obligations and correction](PRUNING.md).
- Compiler behavior, all valid continuous inputs, floating-point status
  flags, arbitrary hidden state, concurrent mutation and other platforms
  remain outside the evidence. There is no universal parity proof.

## Coverage and artifacts

The [ten-project source audit](downstream-imports.json) resolved all
137 available Astropy targets from 49 files. Of those, 116 resolve to the
same objects and 21 to distinct objects. Four targets were unavailable
in the reference profile. [The optional Lightkurve profile](downstream-imports-lk.json)
resolves 139. Importability alone supplies no timing or behavior guarantee.
The [planning inventory](../../api-inventory.md) still lists 25 guarded,
17 partial and 61 delegated entries. The [workflow mix](../../workflow-mix.md)
has **0 of 10** qualifying projects at 100×, with nine required. Its equal
weights are a design choice. No population frequency estimate is available.

[CPython 3.12 wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl) ·
[Source distribution](rastropy-0.13.0.tar.gz) · [104 measured source files](sources.tar.gz) ·
[Regression tests](regression-tests.tar.gz) · [Rebuild verification](raw/rebuild.json)

The build checked 87 distribution inputs. An isolated source rebuild
matched all 48 installed package files, including the native extension.
The source revision is `9fe2d704ba6c6eb50619938e49d54e046ab4980e71a9b70bcdca5e98fd91ccb6`.
The extension digest is `8fd761ec0c0fed082e1b756e49749e5e15527852cb7750fde24db30adca4ee3e`.
The [audit](AUDIT.json) and [manifest](SHA256SUMS) identify the exact
experimental wheel, as the version string is shared with earlier prototypes.
