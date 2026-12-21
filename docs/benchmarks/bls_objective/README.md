# Does the choice of score change an eclipse search?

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
