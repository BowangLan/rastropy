# Does the choice of score change an eclipse search?

**Likelihood recovered 5 of 15 published periods. Depth signal-to-noise
(SNR) recovered those five plus J1513+7037.** Each implementation
searched the same 428,950,215 trial periods across 33 ZTF binaries.
The primary comparison uses the 15 systems in Keller Table 1 with
published periods inside our two search bands. A match requires the
first maximum within one frequency step, before any cuts.

<picture>
  <source media="(max-width: 640px)" srcset="j1513-mobile.svg">
  <img src="j1513.svg" alt="For J1513+7037, the likelihood fit places 346 of 434 observations inside the eclipse. The SNR fit places ten inside and recovers the published period.">
</picture>

[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_objective/compare.html)
· [Read the comparison](KNOWN.md) · [First peaks and alternative labels](periods.csv)
· [Inspect all timings](known-visits.csv)

The likelihood fit covers **76.0%** of a cycle and fails the duration
cut. The SNR fit covers **5.7%** and lands 0.585 grid steps from the
published frequency. We chose this example after seeing the results.
Open the HTML locally to select any of the 33 systems or follow a
measurement across both fits.

The [initial screen](../../../examples/keller_population.py) would
have discarded J1513+7037. It requires a positive difference between
mean and median magnitude. The measured difference divided by the
standard deviation was −0.0071. Applying both the initial screen and
the post-search cuts leaves **four matches with either score**.
These known binaries cannot tell us which score will find more
new systems. On [45,673 later measurements](../score_forecast/README.md),
the SNR solution for this star selected 41 observations with a dimming
contrast of +0.655. The rotation test could not pass on these dates.

## Does SNR recover more eclipses at new positions?

**Yes, with far more candidates to review.** We injected eclipses into
the ZTF photometry of 64 Gaia positions. At four times each source's
median error, SNR recovered **32 of 64** and likelihood **21**. SNR
kept all 21 and gained 11, a change of +17.2 percentage points
(95% interval +7.8 to +26.6).

<picture>
  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">
  <img src="recovery.svg" alt="At four times the reference depth, likelihood recovered 21 of 64 injected eclipses and SNR 32. Without injections, likelihood left 1 lead and SNR 44. After shuffling, likelihood left 0 and SNR 44.">
</picture>

Without an injection, SNR left **44 of 64** positions to review and
likelihood left one. SNR also left 44 after we shuffled the brightness
measurements in time, which removes any periodic signal. Passing the
cuts with SNR is therefore weak evidence for an eclipse.

| 4× injections or controls | Likelihood | SNR |
|---|---:|---:|
| Recovered, every position searched | 21 | **32** |
| Recovered, after the variability screen | 19 | **29** |
| Unaltered positions left to review, with the screen | 0 | 5 |
| Shuffled positions left to review, with the screen | 0 | 4 |

The variability screen kept most of the gain with much less review.
It passed 39 of the 64 injected light curves and 7 of the 64 unaltered
ones. We shuffled each source once, so these counts do not
give a false alarm rate.

[Every scenario and later check](FIELD.md) · [Paired changes](field-pairs.csv) ·
[All 768 fits](field-outcomes.csv) ·
[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_objective/survey.html)
and open the file locally.

Astropy and Rastropy agreed on every fit. Over all 383 eligible
searches, the CPU totals were **4,170 minutes with Astropy and 207 with
Rastropy**. We ran each search once per library, so we report no
speedup interval here. The repeated measurements below do.

## How fast is the same SNR search?

<picture>
  <source media="(max-width: 640px)" srcset="timing-mobile.svg">
  <img src="timing.svg" alt="Total CPU time for depth SNR over all 33 stars. Astropy took 355.55 minutes, earlier Rust took 31.44 and Rastropy took 19.04.">
</picture>

The new build ran **18.68× faster than Astropy** (paired 95% interval
18.01–19.40) and **1.65× faster than earlier Rust** (1.62–1.69).
Both repeat checks passed for each comparison. Peak process memory
was 1,056 MiB for Astropy and 1,070 MiB for the new build on the
primary passes. The CPU minutes sum one-worker visits across five
Linux x86-64 hosts. Times include reading the data and building the grids.

We tested [this source revision](https://github.com/BowangLan/rastropy/tree/755b9ec0f39d075112bafef047ff6d246664f161)
against Astropy 7.2.4 and the [earlier Rust implementation](https://github.com/BowangLan/rastropy/tree/bbc9e4f602ef00c17d73f287f457ffd6c625b9e0).
These timings apply to the SNR objective with unit weights. The
[December 21 previews](../doctor_check/README.md) include the
optimization. Earlier wheels predate it. The
[likelihood measurements](../bls_screen/README.md) ran separately.
Dividing times across the two studies would mix changes in processor,
code and objective.

## Why can a different score move the winner?

A one-day trial can predict either **21 hours** or **3 hours** inside
an eclipse. In this small example, each of eight cycles has one bright
and one dim measurement. Likelihood picks a long interval that excludes
the bright point. Depth signal-to-noise picks the dim point alone.

| Astropy `objective` | Period | Fitted duration | Inside the box | Passes our search cuts |
|---|---:|---:|---:|---|
| `"likelihood"` (default) | 1 day | 21 hours | 56 of 64 | No |
| `"snr"` | 1 day | 3 hours | 8 of 64 | Yes |

Rastropy matches both fits. The [search cuts](METHOD.md#hold-the-observations-and-search-policy-fixed)
exclude a duration longer than half a cycle. This is a constructed
example, with no inference about which objective will work better on
a survey.

## Try both scores

From a [source checkout](../../../README.md#install-with-uv), run
the [example](../../../examples/compare_bls_scores.py) with uv.

```sh
uv run --locked python -m examples.compare_bls_scores
uv run --locked python -m examples.compare_bls_scores --rust
```

Use the same objective in both implementations. Keep the first
maximum when several periods tie.

```python
import numpy as np
import rastropy
from astropy.timeseries import BoxLeastSquares
from examples.compare_bls_scores import demonstration

t, y, periods, widths = demonstration()
model = BoxLeastSquares(t, y)
for score in ("likelihood", "snr"):
    options = dict(method="fast", objective=score, oversample=4)
    original = model.power(periods, widths, **options)
    with rastropy.accelerate_transit_search(workers=1) as scope:
        result = model.power(periods, widths, **options)
    np.testing.assert_array_equal(result.power, original.power)
    first = np.argmax(result.power)
    print(score, result.duration[first], scope.accepted, scope.declined)
```

The repeated periods make ties intentional. The command accepts
`--source J1637+4917` for a real example on the two full grids, which
can take minutes. It reads the same [archived epochs](../keller_sample/epochs.csv)
on both paths. The objectives can optimize different windows at
each period. Ranking a previous likelihood fit by `depth_snr` can
therefore miss the SNR solution. Rastropy keeps Astropy's default.

## Compare the two objectives on ZTF

The [study plan](METHOD.md) specifies two matched experiments. One
compares the two objectives with published periods for **33 known
binaries**. The second compares recovery, spurious leads and support
in later observations at **64 Gaia positions**. For both, we compare
time only between implementations fitting the same objective. The
[earlier timings](../bls_screen/README.md) used likelihood and do
not establish how fast SNR runs.

The stock and Rust workers compare all defined fields, peak indices,
membership masks, post-search cuts, warnings and input state. The
[Rust rejection argument](../snr_screen/PROOF.md) concerns the arithmetic
of skipping a window. The measurements test the whole call empirically.

## Reproduce a batch

To verify the recorded binary results, use a checkout with Git
history. The [verifier](verify.py) checks the five journals and 198
process visits, reconstructs every grid and refits all 117 band
maxima with stock Astropy. All 66 band calls per Rust pass used
the native implementation. The independent refits check recorded
solutions. The full-array digests come from the original run.

```sh
uv run --locked python -m docs.benchmarks.bls_objective.binaries --git --grids --refit --check
```

For a new measurement of the same builds use the measured revision.

Use Linux x86-64 with AVX2 and FMA, Rust 1.100.1, uv 0.13.13, a clean
checkout with Git history, and a fresh output directory for each run.
Practice mode uses compressed times for one known binary or artificial
observations for one Gaia position. It exercises the process order
and verification logic. Keep these records out of the full comparison.

```sh
bash docs/benchmarks/bls_objective/measure.sh /tmp/snr-known known 0 practice
bash docs/benchmarks/bls_objective/measure.sh /tmp/snr-gaia gaia 0 practice
```

For a full run omit `practice`. Select batches 0–4 for `known` or
0–21 for `gaia`. Each can run for hours. The [workflow](../../../.github/workflows/bls-objective.yml)
uses one CPU per batch. The [driver](run.py) flushes an append-only
journal after each visit and requires agreement before continuing.
The first visit stores the science record. Later matching visits
refer to its SHA-256. A disagreement stores both records. An incomplete
batch lacks the footer covering the preceding bytes.
