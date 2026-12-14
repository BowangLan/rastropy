# Kepler-69 period searches with Astropy and Lightkurve

The largest four-harmonic search took **0.758 s** with Rastropy and
**13.849 s** with Astropy. The more inclusive two-harmonic Lightkurve
workflow took **2.820 s** and **8.060 s** respectively. The latter opens
17 FITS products on a warm filesystem, stitches the photometry, builds
the frequency grid, evaluates the periodogram and selects a period.
Each candidate time includes entering and exiting
[the acceleration context](../../lomb-scargle.md).

Eight of twelve cases met the [exploratory speed rule](design.md).
Four were inconclusive. **Zero cleared the 100× screen.** Every
control interval extended beyond the specified ±5% range. These
observations support local performance estimates on this machine.
They do not establish a qualifying project speedup.

[All measurements and controls](METRICS.md) ·
[Interactive timings](timings.html) ·
[Machine-readable audit](AUDIT.json) ·
[Reproduce with uv](REPRODUCE.md) ·
[Proof obligations and open gaps](PROOF.md)

## Why this operation

The [Astropy guide](https://docs.astropy.org/en/stable/timeseries/lombscargle.html)
covers automatic frequency grids, fast algorithms and multiple Fourier
terms. [VanderPlas 2018](https://arxiv.org/abs/1703.09824) discusses the
role of the observing window and interpretation of periodogram peaks.
The [Lightkurve API](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.periodogram.LombScarglePeriodogram.from_lightcurve.html)
and its [versioned implementation](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/periodogram.py#L933-L983)
give a concrete downstream use of Astropy. The two constructor sites
in our [source survey](../development229/raw/calls.json) are version
branches within the same consumer. The current online guide was for
Astropy 8.0.3. The reference for every comparison was Astropy 7.2.4.

We profiled [a separate Kepler example](pilot.py) first. On 13,203 usable
samples of KIC 10666592 and 16,384 frequencies, the two-term fit spent
1.649 of 1.749 profiled seconds inside the per-frequency
`compute_power` calls. [The profile](raw/pilot.log) also shows the
single-term path spends much of its time in an FFT.

Rust now spreads samples onto the FFT grid in Astropy's update order
and builds batches of symmetric Fourier systems. NumPy retains the
FFT and linear solves. Astropy handles method choice, units, time
origins and normalization. Unsupported calls delegate. The speed
difference between single and multiple harmonics is consistent with
eliminating the per-frequency Python work only in the latter case.

## Results on archived photometry

The [benchmark](../../../benchmarks/kepler_periodogram.py) uses
[Kepler-69, KIC 8692861](../development209/raw/kepler69-acquisition209/result.json).
The [same files](../development211/notebook/data.json) occur in more
than one row. These are progressively longer observations of one star.
The largest scale here is its full 17-quarter study baseline.

| Quarters | Usable samples | Frequencies | 1 harmonic | 2 harmonics | 4 harmonics | Lightkurve |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 1,624 | 1,993 | 1.13× | 14.88×* | 21.20× | 2.22× |
| 1–5 | 18,422 | 24,197 | 1.09×* | 14.70× | 23.49× | 2.79×* |
| 1–17 | 64,793 | 86,841 | 0.90×* | 9.46× | 18.27× | 2.86× |

An asterisk marks an inconclusive ratio of wall-time medians. The
one-quarter two-term run and five-quarter file workflow missed the
control point criterion. The two longer single-term intervals include
one. The longest single-term median rose from 203 to 225 ms while
the second Astropy control took 242 ms. No reliable direction follows
from that case. See the [paired intervals](METRICS.md) for all rows.

The first three searches start with a prepared LombScargle object.
They include weighted `autopower`, standard power and peak selection.
Lightkurve uses unweighted two-term `fastchi2` amplitude. All request
0.1 to 12 cycles per day with five samples per peak. On the longest
baseline the strongest periods were about 4.57 days for one and four
terms and 2.74 days for both two-term searches. A peak can depend
on the model and observing window. These results establish no planet
detection or false-alarm probability.

Each case includes one warmup per role and six timed rounds covering
all orders of Astropy, a second Astropy control and the candidate.
The [journal](raw/measure.jsonl) retains all 36 warmups and 216 timed
calls. Intervals resample complete rounds 10,000 times. Six rounds
give limited precision. This was a single-threaded run on CPU 2 with
CPython 3.12.16, NumPy 2.5.5, Lightkurve 2.6.0 and a release wheel
on x86-64 Linux. Timing excludes network, installation, imports and
correctness checks. Other tests and checks used separate CPUs on a
shared host. Cumulative process RSS cannot isolate allocations by role.
Lightkurve warned at import about the optional `oktopus` dependency
for its target pixel model, outside the timed searches.

## Parity and reproducibility

* The [isolated reference](raw/reference.jsonl), [wheel check](raw/gate.jsonl)
  and measured calls matched for frequency and power bytes, shapes,
  unit and storage observations, selected peaks, warning records and
  checked input state. A [fresh replay](raw/replay.log) regenerated the
  same reference and checked a new wheel installation. The
  [independent SVD check](raw/direct.json)
  confirmed all twelve peaks against adjacent bins. The largest
  relative difference at a peak was 3.735 × 10⁻⁵. Matching the FFT
  output preserves its numerical approximation.
* A separate [ZTF DR24](https://irsa.ipac.caltech.edu/Missions/ztf.html)
  comparison used the first 512 qualifying objects in each of two
  epoch ranges, 32–255 and 256 or more, from a single shard. Across
  193,007 usable observations all 1,049,600 power values, peak indices,
  fitted models, parameters and checked input bytes matched. There
  were no warnings. This [untimed survey](raw/survey.json) tests
  additional cadences. The sample is not population weighted.
* The [project suite](raw/complete.log) passed 16,109 tests and 389
  subtests with 11 warnings. [Rust](raw/rust.log) passed 185 tests.
  The [upstream suite](raw/upstream.log) passed 1,632 tests in each
  mode. Focused and staged runs overlap those counts. The
  [verifier suite](raw/verifier.log) passed 116 tests. An independent
  [rebuild](raw/rebuild.json) matched all 66 installed payloads,
  including the native library.
* [37 solver checks](raw/proof.json) cover modeled indices, bounds and
  real-arithmetic identities. Byte parity and failure handling remain
  empirical, including [80 additional edge cases](raw/stress.json).
  See the [limitations](PROOF.md) for BLAS, floating point and state
  assumptions.

The [API inventory](../../api-inventory.md) now lists 38 guarded and
29 partial entries among 103 selected entries. The other 36 use
Astropy. Entries can share implementations. The [workflow sample](../../workflow-mix.md)
still has zero qualifying projects out of ten, with nine needed.
This study adds a period search alongside the selected Lightkurve
transit recipe. It earns no additional project vote and supplies no
population frequency estimate.
