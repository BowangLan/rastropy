# From elapsed seconds to a selected photon catalog

On **3,776,789 Fermi LAT photons**, opening the FITS file through
energy selection took a median **3.135 seconds in Astropy and 1.420
seconds in Rastropy**. That is **2.21×** with a paired 95% interval of
1.99–2.66×. With the same scopes the previous wheel took 2.299 seconds,
giving a direct improvement of 1.62× (1.47–1.81×).

| File to selection | Astropy | New wheel | Ratio (95%) | Exploratory result |
|---|---:|---:|---:|---|
| 100,000 photons | 89.7 ms | 60.9 ms | 1.47× (1.30–1.66) | Inconclusive |
| 1,000,000 photons | 727.5 ms | 318.6 ms | 2.28× (2.12–2.67) | Faster |
| 3,776,789 photons | 3,135.0 ms | 1,420.3 ms | 2.21× (1.99–2.66) | Faster |

Prepared FITS-order addition on one million rows also passed the
exploratory rule at **7.95×** (7.01–8.53×). The remaining six of nine
comparisons were inconclusive because their stock medians differed by
more than 5%. No control interval stayed entirely within ±5% of equality.
These results need replication. No case met the 100× screen.

[All nine measurements](METRICS.md) · [Interactive timing comparison](timings.html) ·
[Evidence and limits](PROOF.md) · [uv replay](REPRODUCE.md) · [Machine-readable audit](AUDIT.json)

## Why this expression

[NASA's LAT column guide](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
describes time since the mission reference. [Gammapy 2.2's event reader](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/io.py#L31-L47)
combines a reference from metadata with a quantity of elapsed seconds.
In [the previous build's profile](raw/profile.log), processing
3,776,789 photons with both acceleration scopes spent 1.43 of 2.37
seconds in `Time.__add__`. The initial conversion of a big-endian
quantity alone took 1.03 seconds. Profile runs only informed the
implementation choice. They do not contribute timing samples.

The [Rust kernel](../../../rust/src/time_scale.rs) reads native and
byte-swapped binary64 durations. It keeps all three normalization steps
in order while avoiding intermediate full-length arrays. The Python
wrapper handles the time replica, invalidated offsets and delegation.
Use [`rastropy.time.Time` or the scoped API](../../time-scales.md) with
existing Astropy imports. UTC and unsupported inputs keep the reference
operator. The unmodified Astropy installation remains a dependency.

## What ran

The [locked design](design.md) compares [two development wheels](raw/plan.sha256)
on one processor, in separate processes, sequentially with numerical libraries
limited to one thread. Both candidates enter the same scopes. Their controls
invoke the original Astropy objects outside those scopes. The earlier wheel
includes acceleration for eligible day splits and stacking. The new wheel
also performs scalar epoch arithmetic on both byte orders. The changed files
include the native identity required by an unrelated MAD guard. All
67 installed package files matched the [rebuild from the source distribution](raw/rebuild.json).

We kept the first 100,000, first million and all rows of [Fermi LAT week
448](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits).
These are overlapping sizes, with 5, 22 and 106 runs. Each prepared
[addition](experiment.py) excludes file access and packing. The
[file workflow](../../../benchmarks/fermi_stack.py) includes opening the
FITS file, preparing the columns, calculating times, splitting runs,
building and stacking Gammapy event lists and selecting 1–100 GeV.
The resulting tables contained 11,436, 76,219 and 328,009 photons.
The repeated file accesses can benefit from the operating system page
cache. Neither a cold disk nor a network download is timed.

The [reference](raw/reference.jsonl) had no Rastropy import. The separate
[correctness run](raw/gate.jsonl) checked both candidates and both controls.
Then [36 warmups and 432 timed calls](raw/measure.jsonl) were checked
against those saved observations. Only the warmups and correctness pass
collected dispatch counts. The statistical unit is a round of four calls.
We used twelve balanced rounds per case, resampling whole rounds 10,000
times to form percentile intervals. The exploratory rule uses the measured
difference between stock controls and the candidate interval. Control
noise can render a large point estimate inconclusive.

## Additional parity evidence

* [H.E.S.S. public test release](https://arxiv.org/abs/1810.04516).
  The original Gammapy reader converted all four archived observations
  with Rust, using its native-order time column. Both `EventList.from_stack`
  and repeated in-place stacking yielded 30,129 events, 1,131 within
  0.2° of the test position. Each path reproduced the same 46 warning
  observations as its stock reference. [The trace](raw/hess.json) checks
  metadata, input preservation and edits to returned objects.
* [Installed-wheel tests](raw/complete.log) passed 16,684 cases and
  389 subtests with 11 warnings. A separate [Rust run](raw/rust.log)
  passed 190 tests. A focused selection of twelve upstream Astropy time
  modules passed 921 cases in each mode plus 23 in each with optional
  dependencies installed. Nine expected failures and one deselected case
  remain separate. These test counts overlap.
* [All 240 format cases](test_formats.py) matched on the checked public
  observations. The [private format comparison](raw/format-types.log)
  recorded 40 differences in the local class. Four local formats use
  specialized classes and delegate arithmetic. See [the distinction](PROOF.md#format-identity).
* [The numerical sweep](raw/sweep.json) compared 956,880 two-part results
  bitwise. [Twenty checks](raw/proof.json) establish local properties under
  explicit premises. The [remaining obligations](PROOF.md) include whole
  operator equivalence and intermittent differences in x87 metadata seen
  during a separate guard stress experiment.

## Relation to the project target

[The survey](../../workflow-mix.md) counts 2,848 direct call sites across
ten public projects. With optional dependencies, [this installation](raw/extended.json)
resolved all 260 names. Of 85 names in at least two projects, 15 resolve to
distinct callables, accounting for 549 of 2,244 recurring sites. A different
callable can still delegate. Static resolution counts neither accelerated
calls nor users. The [103-entry API inventory](../../api-inventory.md)
remains at 39 guarded entries, 29 partial and 35 reference entries. These
operators expand one existing entry.

Fermi and H.E.S.S. here exercise parts of one project's science analysis.
Neither establishes an end-to-end Gammapy spectral fit. The
[ten-project engineering target](../../workflow-replay/execution-status.json)
remains at zero qualified projects out of ten, with nine required.
No population estimate for astronomers follows from this sample.
