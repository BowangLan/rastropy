# Radius searches on SDSS quasars and simulated surveys

**The corrected wheel ran the full SDSS calculation in 0.97 seconds at the
median, compared with 35.74 seconds in Astropy.** That is **36.77×** from
the compressed file. Starting from the same columns already in memory
gave **196.75×**. Both scopes included calculating the aperture of each
quasar, building a new catalog, searching for neighbors and selecting the
background objects. The same run supplied both clocks.

[Measurements](METRICS.md) · [Interactive comparison](timings.html) ·
[Methods and sources](METHOD.md) · [Proof obligations](PROOF.md) ·
[State discrepancy](STATE.md) · [Audit](AUDIT.json) · [Raw records](raw/) ·
[Checksums](SHA256SUMS)

## What a caller can use

The [API guide](../../sky-search.md) covers free functions and catalog
methods. The library accelerates eligible `search_around_sky` and
`search_around_3d` calls. Astropy still supplies frame semantics and
separations. A real SciPy catalog KDTree remains available across calls.
Rust constructs a bounded spatial grid from its coordinates and preserves
the reference traversal order for per-source radii. Ambiguous cases return
to the reference implementation at row or call granularity.

The [corrected wheel](current/rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
and [source distribution](current/rastropy-0.13.0.tar.gz) include the
[alignment correction](align.patch). Both the original and corrected
source distributions rebuilt to the same 49 package files as their
respective wheels. The source change is limited to the Python adapter,
which copies a misaligned radius buffer before calling native code.
The original wheel rejected that legal input. Both wheels contain the
same Rust extension. The older build is retained for audit purposes.

## How much the scope matters

| Observed case | Astropy median | Rastropy median | Ratio and paired 95% interval |
| --- | ---: | ---: | ---: |
| Prepared tree, original wheel | 27.79 s | 0.067 s | 415.75× [354.41, 508.68] |
| Fresh tree, original wheel | 30.91 s | 0.152 s | 203.21× [159.64, 249.66] |
| Read file through selection, Astropy cosmology on both sides, original wheel | 30.71 s | 2.48 s | 12.36× [11.75, 12.59] |
| Loaded columns through selection, both imports, corrected wheel | 34.15 s | 0.174 s | 196.75× [131.88, 297.88] |
| Read file through selection, both imports, corrected wheel | 35.74 s | 0.972 s | 36.77× [33.53, 49.17] |

Parsing the gzip file alone took 0.739 seconds on the candidate side
in the last comparison. Each stage has its own median, so these times
need not add exactly. All five ratios above passed the harness's
reference-control point screen. The corresponding control intervals
were too wide to establish repeatability within 5%. The two-import run
had five measured rounds on a shared host. The [detailed tables](METRICS.md)
also retain the first two-import run and all inconclusive results.

## How much the data matters

For a separate angular radius per query, the initial generated measurements
fell from 196.98× at 10,000 queries against 100,000 positions to 83.51×
at 100,000 against a million and 29.07× at 250,000 against five million.
With five million catalog rows, a single shared angular radius yielded
an inconclusive 1.73× and a different physical radius per query yielded
3.66×. The shared-radius reference already uses a batched tree search.
With the individual radii, the Astropy Python loop and repeated Quantity
conversions account for much of the avoidable work. Grid construction
and output materialization still scale with the data.

The 31-round medium confirmation on the corrected wheel measured
223.22× for individual angular limits, 4.33× at fixed angle and 24.59×
for individual physical limits. All three passed the median control
screen. The control intervals extended outside 0.95–1.05×. These are
generated workloads and do not qualify as observed survey pipelines.
The corrected wheel also [reran all 12 original cases](raw/current-replay.json)
against the saved reference outputs and matched all 50 arrays. The
large and super timing samples still describe the original wheel.

## Correctness evidence

* All 105,783 quasars from the [SDSS DR7 catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  took part in a self-search with a one-proper-megaparsec aperture.
  There were 112,222 ordered pairs before the redshift selection,
  including 105,783 self-pairs. Requiring the second redshift to exceed
  the first by more than 0.2 retained 3,192 pairs. These choices define
  a benchmark, with no inference about physical association.
* Across both two-import runs, every one of 36 calls matched the same
  six arrays byte for byte. Rust Planck18 changed 75,028 aperture values
  relative to Astropy. The largest difference was 1.82 × 10⁻¹² arcsec,
  or at most 5.32 × 10⁻¹⁵ in relative terms. The two versions produced
  the same selected rows, including their order.
* The independent declination scan checked 13,855,648 possible pairs
  before its final angular comparison. Its complete set matched the
  reference. Over ten distinct inputs, the independent calculation
  tested 53,428,429 candidates and matched 659,002 returned pairs. Additional [observed checks](survey_controls.py) found 6 and
  92 directed non-self pairs at 7 and 20 arcsec, and 4 within a comoving
  distance of 1 Mpc. Each of these tests checked all rows.
* All 33 Astropy matching tests passed with the original import and with
  the coordinate import redirected. The 35 radius calls in those tests
  delegated. The [separate native tests](../../../tests/test_sky_search.py)
  exercise dispatch, exact arrays, warnings, exceptions, cache reuse and
  replacement, writable outputs, empty and coincident groups, boundaries
  and 512 exhaustive comparisons on a finite domain.
* Before the installed-wheel recheck, three tests omitted the new input
  argument or buffer binding. One new forwarding test used a mock that
  correctly failed the native-dispatch requirement. The final test
  asserts that rejection. The corrected wheel passed 1,571 targeted
  checks including 28 misalignment regressions. The [audit tests](test_verify.py)
  rejected 24 deliberately invalid observations or reports.
* The initial integrated suite found one [x87 state difference](STATE.md)
  in a time-series guard. A separate 118-test run passed. The corrected
  wheel then passed the [complete suite](raw/current-full.log) with
  10,518 tests and 389 subtests. Rust passed [136 tests](raw/rust.log).
  Complete equivalence of ambient machine state remains open. The evidence does
  not establish uniform equivalence over all floating-point inputs.

## Coverage

The two observed scopes and generated cases contribute **zero project
votes** to the fixed [public workflow mix](../../workflow-mix.md).
The survey is a separate case study outside the ten selected project
replays. The [API inventory](../../api-inventory.md)
contains 26 guarded, 17 partially accelerated and 60 delegated entries
among 103 selected entries. The engineering score remains **0 of 10**
complete projects qualified at 100×, with 9 required. Neither the API
inventory nor the import survey establishes a popularity percentile.
