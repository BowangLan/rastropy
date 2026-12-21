# How many points contributed to the fitted eclipse?

Consider an eclipse five samples wide that begins at the first exposure.
**Five points** contribute to Astropy's fast fit. Asking Astropy for a
`transit_mask` of the same fit returns **four**. Rastropy matches both
results. The distinction matters if you require five observations inside
an eclipse.

| Observation time in units of 1/32 day | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Measured value | −1 | −1 | −1 | −1 | −1 | 0 | 0 |
| In the winning bins | **Yes** | Yes | Yes | Yes | Yes | No | No |
| In `transit_mask` | **No** | Yes | Yes | Yes | Yes | No | No |

The [fast fitter](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
places phase zero in the first bin. The five-bin interval includes
the left endpoint. The [public mask](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/core.py)
uses a strict distance comparison. Here the center is 5/64 day
and half of the duration is exactly 5/64 day, so the point at zero
is excluded. All these fractions have exact binary representations.

## Try it with either implementation

```python
import numpy as np
from astropy.timeseries import BoxLeastSquares
from rastropy import accelerate_transit_search

t = np.arange(32) / 32
x = np.where(t < 5/32, -1.0, 0.0)
model = BoxLeastSquares(t, x)
periods = np.ones(8)
widths = np.arange(5, 9) / 32
stock = model.power(periods, widths, oversample=5)
with accelerate_transit_search():
    rust = model.power(periods, widths, oversample=5)

for result in (stock, rust):
    k = np.argmax(result.power)
    assert result.depth[k] == 1 and result.log_likelihood[k] == 2.5
    mask = model.transit_mask(
        t, result.period[k], result.duration[k], result.transit_time[k]
    )
    print(np.flatnonzero(mask))  # [1 2 3 4]
```

The likelihood of 2.5 with unit depth follows from five unit weights
times 1²/2. Eight identical trial periods also exercise first-maximum
selection. The [test](../../../tests/test_bls_window_replay.py) repeats
this with different uncertainties and both objectives.

## What happened on real observations?

We independently reconstructed the maximum of each of the 66
[original unweighted likelihood searches](../keller_sample/README.md)
with the [scalar replay](audit.py). It uses the frozen measurements,
trial period, duration grid and oversampling. It rebuilds the phase
bins and their circular padding in order, accumulates binary64 sums
and examines every start and duration at that period. It checks the
winning depth, duration, center, score and geometric mask before
reporting which individual observations entered the bins.

On 12 of 66 band maxima the two sets differed. After picking the
stronger band, four of 33 systems had a difference. Each differed
by one point. In the first three rows below, exposure zero lands
exactly on the left boundary as in the example. For J2029+1534,
exposure 91 (counting from zero) lands 0.535 seconds before the
phase wrap in bin 202. Astropy copies bin 1 into bin 202 when
padding its array. That observation contributes to the geometric
mask and disappears from the fitted bins. Rastropy preserves the
same padding order.

| Strongest period per system | Binned fit | Geometric mask |
|---|---:|---:|
| J1513+7037 | 347 | 346 |
| J0538+1953 | 184 | 183 |
| J1749+0924 | 220 | 219 |
| J2029+1534 | 143 | 144 |

All four fitted durations exceeded half an orbit. None would have
crossed the five-observation threshold. We keep the public mask for
all selection cuts and inspect the bins only to explain a fit.
This check covers the winners on the stated Linux x86-64 stack.
It assumes the input periods and the recorded maxima, so it cannot
show by itself that no other period achieved higher power.

```sh
uv run --locked --no-sync python -m pytest -q tests/test_bls_window_replay.py
```
