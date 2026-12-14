# DESI spectral conversions in Astropy and Specutils

The largest rest-frame frequency conversion fell from **362 ms to
118 ms** across 15,982,174 wavelengths. The 3.07× ratio passed our
exploratory rule. The largest prepared Specutils conversion measured
1.20×. We found **no reliable speedup for the FITS-to-Specutils
pipeline**. The largest pipeline median increased from 2.40 to 2.79 s,
and the control comparison was unstable.

The new `rastropy.accelerate_spectral()` scope is opt-in. It enables
Rust through two more [inventory methods](../../api-inventory.md),
`Quantity.to` and `Quantity.to_value`. The 103 fixed rows now include
34 guarded, 21 partial and 48 reference paths. The existing factories
remain Astropy functions. These counts establish neither native
coverage of 80–90% of popular calls nor the frequency of actual use.

[Usage](../../spectral-units.md) · [All timings](METRICS.md) ·
[Interactive measurements](timings.html) · [Correctness evidence](PROOF.md) ·
[Reproduction](REPRODUCE.md) · [Machine-readable audit](AUDIT.json)

## Workflow evidence

The [public-code survey](../development229/SURVEY.md) found direct
Quantity calls in eight of the ten selected distributions. The
[underlying records](../development229/raw/calls.json) include
46 `spectral()` calls in spectral-cube, Specutils and SunPy and nine
`spectral_density()` calls in Specutils. The [Astropy guide](https://docs.astropy.org/en/stable/units/equivalencies.html)
describes spectral unit conversions and the
[flux density API](https://docs.astropy.org/en/stable/api/astropy.units.spectral_density.html)
takes a spectral location. The [Specutils guide](https://specutils.readthedocs.io/en/stable/spectrum.html)
explains the spectrum object. Here the pinned version 2.5.0
`Spectrum.with_flux_unit` copies a spectrum and converts its data and
uncertainty through Astropy.

These measurements cover a specific operation in a real downstream
library. The [selected project](../../workflow-mix.md) additionally
requires SDSS continuum fitting, normalization and equivalent width.
The DESI study contributes zero project votes. The engineering target
remains **nine qualifying projects, with zero of ten verified**.
No representative population weights were inferred from code counts.

## Data and calls

The [DESI Early Data Release](https://data.desi.lbl.gov/doc/releases/edr/)
and its [science paper](https://arxiv.org/abs/2306.06308) describe the
observations. We downloaded the
[Fuji coadd](https://data.desi.lbl.gov/public/edr/spectro/redux/fuji/healpix/sv3/dark/260/26065/coadd-sv3-dark-26065.fits) and
[Redrock table](https://data.desi.lbl.gov/public/edr/spectro/redux/fuji/healpix/sv3/dark/260/26065/redrock-sv3-dark-26065.fits) for SV3 dark-time region 26065.
All 3,466 target IDs matched in file order. We retained a single
detector arm on each side of the 5,780 and 7,570 Angstrom cuts.
This yields 7,781 bins per spectrum. These cuts, the redshift selection
and the choice of prefix sizes define this benchmark. They do not
constitute scientific quality recommendations.

The [benchmark](../../../benchmarks/spectral_units.py) uses the original
FITS flux scale and float32 storage. The mask combines nonzero quality
flags and invalid inverse variance. Standard deviations are infinite for
invalid inverse variance, preserving their meaning at masked samples.
Flux density is converted to Jy. For frequency conversion, form the
rest wavelength grid using the observed wavelength divided by 1 + z
for positive redshifts with ZWARN equal to zero, then convert to Hz.
The [raw-byte calculation](oracle.py) also verifies the sign offset
on the FITS masks and the float32 division that precedes the float64
wavelength factor in the flux conversion.

| Task | Medium | Large | Entire eligible sample |
|---|---:|---:|---:|
| Prepared flux array | 0.971× | 1.044× | 1.528× |
| Prepared rest wavelengths | 0.829× | 0.928× | **3.066×** |
| Prepared Specutils Spectrum | 0.931× | 0.891× | **1.202×** |
| FITS to converted Spectrum | 1.031× | 1.048× | 0.860× |

The bold results passed the exploratory rule. The other ten were
inconclusive. Medium and large use 64 and 512 spectra respectively.
The full sample contains 3,466 targets for prepared flux and Spectrum
operations and 2,054 for rest frequencies and the file pipeline.
The subsets overlap. The largest combined grid has 26,968,946 samples,
including 5,657,962 flagged positions. The pipeline includes file open
and close, selection, mask and uncertainty preparation, construction
and conversion. All outputs remain in memory. These measurements
exclude initial downloads and process startup.

## Interpretation

* The [first pilot](raw/kernel.log) showed that two divisions could
  be slower than separate NumPy operations on smaller float64 arrays.
  The [second pilot](raw/kernel2.log) evaluates a kernel that also
  reuses squared-wavelength factors for repeated grids. The final
  threshold leaves the smallest tested rest grid in Astropy. These
  pilots guided implementation and are excluded from the estimates.
* In the [preflight](raw/gate.jsonl), eleven cases reached Rust.
  Each Specutils conversion used one fast flux calculation. Infinite
  uncertainties trigger reference conversion. Specutils' deep copy
  and Astropy file, mask and uncertainty work remain part of the
  measured cost. Reaching Rust does not guarantee an improvement.
* Each role ran once per round for six balanced permutations.
  [The design](design.md) requires controls to detect timing variation.
  The largest flux conversion's speed interval excluded one, yet the
  two identical Astropy medians gave an A/A ratio of 0.884. For the
  largest file pipeline A/A was 0.803. Both miss the exploratory
  control requirement. **No** control interval fit entirely within ±5%
  and no speed interval reached 100×. The [full table](METRICS.md)
  includes these controls, CPU times and shared peak memory.
* The single-thread worker ran on CPU 2 of this three-vCPU AMD EPYC
  environment while separate checks could run on the other CPUs.
  Buffered local reads, file page cache, allocation, scheduler and
  memory pressure can influence the results. The six rounds cannot
  characterize all hardware or applications.

## Release checks

The [installed suite](raw/complete.log) passed 15,478 tests and
389 subtests with 11 warnings. All 176 Rust tests, 557 focused wheel
cases, 960 existing MAD qualification cases and 98 verification checks
passed. The six reviewed upstream modules had 1,093 passes, 11 skips
and one expected failure both before and during the scope. The
[earlier processor-state failure](../development233/PROOF.md#full-suite-failure-retained)
did not recur on this run. Its cause remains unresolved.
[Rebuilding the source distribution](raw/rebuild.json) reproduced all
63 installed payloads. The [fresh preparation replay](raw/replay.log)
checked the raw input calculation, reference outputs and installed wheel.
Full Astropy parity remains unproved.
