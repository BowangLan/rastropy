# Candidate astronomy API inventory

This is a planning inventory of **103 selected entry points**, spanning numerical
functions, methods, constructors, properties and a few named scientific objects.
Selection is based on the current implementation, installed Astropy public APIs,
and the workflows represented in this repository. It is **not an empirical
popularity ranking**, a representative sample of astronomers, or a denominator
that establishes the original 80–90% workflow target. Rows can share one kernel;
counting derived methods separately does not create independent implementations.

The [catalog sorting extension](table.md#sorting-catalogs) adds a guarded
`Table.argsort` and partially accelerates `Table.sort` through it, including
QTable. These methods are outside the frozen 103-entry count.

The [jackknife extension](statistics.md#delete-one-jackknife) provides
one more public function outside this count. The six supported NumPy
statistics share a row-reduction implementation and contribute no
additional entries to the original inventory.

[Coordinate and WCS copying](frame-copies.md) accelerates internal work
in existing callers of `copy.deepcopy`. The Rust helper copies a bounded
representation dictionary, and a separate Python hook initializes the WCS
copy. Neither adds an entry to the 103-entry count.

The [batch index lookup](table.md#batch-lookup-by-observation-id) also
serves `loc` and `loc_indices` through one search kernel. These properties
are outside the original 103-entry inventory. Coverage counts stay on the
same denominator.

Route labels describe the current tree:

* **G — guarded native:** this entry point can directly invoke Rust within an
  explicit supported domain. Other inputs delegate to Astropy. This label makes
  no speed guarantee at a particular size or on a particular machine.
* **P — partial/derived native:** execution can include a native inner operation
  together with Astropy work, or the entry is an object exposing guarded methods.
* **R — reference:** this entry point executes Astropy. A local subclass can
  retain Astropy's constructor while overriding selected methods. Forwarded
  exports and constructors are not new independent implementations.

There are 49 G rows, 47 P rows and 7 R rows in this deliberately selected list.
[`fits.getdata`](fits-images.md#reading-image-arrays) in row 36 can locate
unscaled images in Rust and use Astropy for the array read.
[`fits.getheader`](fits-images.md#reading-editable-headers) in row 37
can read local header spans directly in the new scope. The separate
[`fits.getval`](fits-images.md#reading-one-keyword-from-each-exposure)
and [`fits.info`](fits-images.md#printing-fits-summaries) shortcuts
are outside this fixed list.
[`LambdaCDM`](cosmology.md#curved-lambdacdm-distances) in row 86 can
use three scoped Rust integrals. Astropy still constructs the model.
[`SkyCoord.apply_space_motion`](coordinates.md#stellar-proper-motion) in row 21
can use Rust for representation changes in an explicit scope. Its epoch
propagation remains with Astropy and ERFA.
[`EarthLocation.from_geodetic`](coordinates.md#earth-fixed-positions) in row 20
can use Rust for numeric positions on three ellipsoids in an explicit scope.
[`hstack`](benchmarks/development362/PROOF.md) moves row 47 to guarded
native. It combines plain columns of matching length in input order.
`QTable` in row 44 now counts as partial. Both [plain numeric rows](table.md#constructing-tables-from-rows)
and [columns of scalar angles](coordinate-batches.md#lists-of-numbers-or-angles)
can use Rust inside the constructor. The angle constructors share that same
packing step and add no rows to this inventory.
[Celestial axes and projected pixel sizes](benchmarks/development360/PROOF.md)
move row 56 to partial and row 57 to guarded native. The area utility
and the unit-bearing method share this work and add no rows.
The [SDSS map comparison](benchmarks/development357/README.md) moves row 39
to partial. A supplied table header can use Rust to copy and strip cards.
The [continuum study](benchmarks/development316/README.md) moves row 91
to partial. The scope builds the basis and leaves the numerical solve to Astropy.
The [HI4PI study](benchmarks/development315/README.md) moves row 71
to guarded native for repeated calls through the scoped callback.
The [solar line study](benchmarks/development312/README.md) moves row 87
to partial. The model and solver remain Astropy objects.
The [offset study](benchmarks/development307/README.md) moves row 22
from reference to guarded native after Astropy has initialized the frame.
The `Time.jd` property counts as partial because the standard float result
uses Astropy, while explicit text output can use native formatting.
The sampled and binned time-series constructors now use one shared
[order check](benchmarks/development303/README.md) when building a new
time index. Both retain reference class identity and metadata. Neither
`Time.argsort` nor the related lookup properties add a new row.
`Cutout2D` uses the new [scoped interval calculation](benchmarks/development302/README.md)
twice per supported cutout. It stays a reference class. Neither the
underlying `overlap_slices` helper nor the downstream Photutils centroid
function adds another entry to the fixed inventory.
The two Gaussian kernel classes share one [integration implementation](benchmarks/development301/README.md).
Both count as partial because only construction with `mode="integrate"`
can use the new scope. The separate `discretize_model` entry point stays
outside this fixed list.
Those are inventory counts, not accelerated-workflow coverage percentages.
Native paths are numerical implementations with empirical differential evidence;
none acquires a formal proof of full Astropy equivalence from this inventory.

Two additional methods, `SkyCoord.to_string` and `Angle.to_string`, have
[guarded formatting paths](coordinate-formatting.md) outside the original
103 rows. They share one renderer. The [survey export study](benchmarks/development233/REPORT.md)
keeps the inventory fixed so these additions leave earlier counts comparable.

[Observer corrections](time-scales.md#observer-corrections) extend the
same library beyond these rows. `Time.ut1`, `Time.sidereal_time` and
`Time.light_travel_time` have guarded paths for repeated dates.
The [observer study](benchmarks/development254/REPORT.md) measures
the public calculations with individual sky directions. These three
methods also remain outside the original count.

For a separate ranking based on direct calls in downstream source files, see
[the ten-release survey](benchmarks/development229/SURVEY.md) and the
[original selected files](benchmarks/development218/DIRECT.md). Their targets include
constructors, decorators and exceptions and overlap only part of this inventory.
The [recurrent-name comparisons](benchmarks/development244/RECURRENCE.md)
exercise all 85 names used by at least two scanned projects in automatic
and forced-reference modes. A passing example can still delegate to Astropy.
The [per-project sample](benchmarks/development254/CALLS.md) expands
the comparisons to 128 names covering 2,659 of 2,848 recognized sites.
It also measures the effect of leaving each project out of the selection.

## Units and constants — 10 entries

These modules share the actual Astropy classes, unit registry and constants.
[Import/state tests](../tests/test_compat.py) check module identity, a temporary
custom unit, a specified unit-conversion failure, and representative quantity
use. The `units` benchmark checks a wavelength-to-frequency workflow. That does
not independently test every equivalency, constant, dtype or registry mutation.

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 1 | `units.Quantity` | G | [Collect and iterate over measurements](quantity-collection.md) on the shared class. Add `scalars=True` for [individual numbers](quantity-collection.md#creating-individual-measurements). |
| 2 | `Quantity.to` | P | [Spectral conversions](spectral-units.md) can reach Rust through the shared unit converter. Quantity view creation, metadata and ordinary unit changes stay with Astropy. |
| 3 | `Quantity.to_value` | P | The same numerical path after reference equivalency resolution. Same-unit views and other equivalencies stay with Astropy. |
| 4 | `units.Unit` | P | [Scoped parsing](unit-parsing.md) recognizes bounded expressions and prunes spelling suggestions. Astropy retains construction, registry lookup, arithmetic and errors. |
| 5 | `units.spectral` | R | The factory and cached equivalencies remain Astropy's. [Tests](../tests/test_spectral.py) cover both directions of all ten pairs. |
| 6 | `units.spectral_density` | R | The original factory builds the equivalencies. The [DESI benchmark](benchmarks/development234/REPORT.md) measures their use. |
| 7 | `units.dimensionless_angles` | R | No dedicated workflow benchmark or differential grid. |
| 8 | `constants.c` | R | Same reference scientific object; not an accelerated function. |
| 9 | `constants.G` | R | Same reference object; constant-system selection remains Astropy state. |
| 10 | `constants.sigma_sb` | R | Same reference object; no independent constants implementation. |

## Coordinates — 12 entries

[Domain and numerical contract](coordinates.md),
[differential tests](../tests/test_coordinates.py), and
[adversarial graph/state/serialization tests](../tests/test_coordinates_extra.py)
cover the native paths. `rastropy.coordinates.sky_coordinate` now exposes the
same local SkyCoord as the package. `rastropy.coordinates.matching` now exposes
the local radius searches. The local `funcs` module exports guarded
`concatenate` and `get_sun` helpers. The latter is an additional path
outside this fixed twelve-entry list. For existing imports,
[observing acceleration](coordinates.md#repeated-observation-times)
can reuse exact Earth ephemeris and rotation rows in an explicit scope.
Other coordinate modules remain reference aliases.
The [ten canonical shims](parity.md#canonical-deep-imports-in-07) extend
import routing without redirecting unchanged downstream Astropy imports.
The local `SkyCoord` is a subclass: exact class/pickle identity differs, and ECSV
writes the canonical Astropy tag and restores a reference object.

| # | Entry point | Route | Native domain / evidence / remaining gap |
| --- | --- | --- | --- |
| 11 | `coordinates.SkyCoord(...)` | G | [Combined ICRS text](angle-parsing.md#combined-sky-positions), [numeric degrees](coordinate-batches.md#numeric-columns), [table and FITS columns](coordinate-batches.md#table-and-fits-columns) and [lists of directions](coordinate-batches.md) via the local constructor or scoped original. Other inputs delegate. |
| 12 | `SkyCoord.transform_to` | G | Ordinary direction-only ICRS↔Galactic catalogs, N≥8,192; trusted builtin matrix chains. Pole/wrap-sensitive subsets use reference work. Graph/state and mixed-dispatch tests apply. |
| 13 | `SkyCoord.separation` | G | [Prepared degree components](coordinates.md#degree-separations) with matching shapes or a scalar, float32/64 up to 16M. The scope retains Astropy frame preparation. Local non-degree pairs retain the older same-frame float64 limits. |
| 14 | `SkyCoord.position_angle` | G | Same-frame direction catalogs, 256≤N≤32,768; degenerate orientation guard. |
| 15 | `coordinates.angular_separation` | G | Bounded finite float64 angular inputs, broadcast 256≤N≤131,072; unitless radians or ordinary angular quantities. |
| 16 | `coordinates.position_angle` | G | Corresponding angular domain, 256≤N≤32,768; poorly conditioned cases use reference arithmetic. |
| 17 | `SkyCoord.match_to_catalog_sky` | G | [Fresh direction matches](sky-search.md#first-match-on-large-catalogs) can use a temporary Rust index. SciPy resolves close ties. [Repeated queries](sky-search.md#repeated-matches) can skip catalog conversion. |
| 18 | `coordinates.search_around_sky` | G | [Sparse angular search](sky-search.md) on same-frame ICRS and Galactic catalogs with scalar or per-source radii. Also supports physical-distance searches. |
| 19 | `coordinates.concatenate` | G | [Homogeneous ICRS and Galactic directions](coordinate-batches.md). The original helper retains warning and representation behavior. |
| 20 | `EarthLocation.from_geodetic` | G | [Geographic positions to Cartesian coordinates](benchmarks/development363/PROOF.md) in WGS84, WGS72 and GRS80 for scalars and 1D tracks. |
| 21 | `SkyCoord.apply_space_motion` | P | [Rust projects unit-spherical positions and rates](benchmarks/development365/PROOF.md) under `accelerate_space_motion()`. Epochs, propagation and frames use Astropy and ERFA. |
| 22 | `SkyCoord.spherical_offsets_to` | G | [Fixed or paired offsets](coordinates.md#angular-offsets) in warmed ICRS or Galactic frames, up to 2²⁶ directions. |

## Time — 12 entries

The public `Time` is a local subclass with guarded datetime64 parsing
and [guarded scale conversion](time-scales.md). ERFA computes calendar fields.
Rust assembles ISO/ISOT/YDAY strings and directly computes datetime64 integer
counts from those fields for guarded batches. The direct path retains inferred
D/m/ns units, current NumPy wrap/NaT behavior and Unicode fallback for leap-second
conversion failures; see the [time contract](time.md).
[Time differential tests](../tests/test_time.py),
[cross-module persistence tests](../tests/test_integration_new.py) and
[registry/import tests](../tests/test_imports.py) cover the calendar path.
[Time scale tests](../tests/test_time_scales.py) cover UTC, TAI, TT and
the two-part arithmetic used in event preparation. [Exposure tests](../tests/test_exposure_time.py)
cover JD and MJD input and scale changes crossing TT and TDB. Scalar epoch
addition and subtraction with duration arrays share the [arrival
time path](benchmarks/development240/REPORT.md). They belong to the
existing Time entry. TimeDelta retains its original class.
`rastropy.time.core.Time` is the same local class as `rastropy.time.Time`;
the original Astropy class and registries remain separate. The opt-in
datetime64 scope temporarily wraps original format methods.

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 23 | `time.Time(...)` | G | [Rust datetime64 conversion](time.md#reading-datetime64-arrays) to two-part Julian dates with active ERFA UTC day lengths and guarded splitting of [numeric](time-scales.md#repeated-exposures) or [text](time-scales.md#julian-dates-in-text-columns) JD and MJD columns. |
| 24 | `time.TimeDelta(...)` | P | The original class can use Rust for two-part day and second arithmetic in the [time scope](time-scales.md). |
| 25 | `Time.utc` | G | TT or TAI to UTC with three inverse iterations and live ERFA leap checks. See the [Fermi study](benchmarks/development235/REPORT.md). |
| 26 | `Time.tai` | G | Eligible UTC or TT batches to TAI, with separate normalization of the Julian day. |
| 27 | `Time.tt` | G | Eligible TAI or UTC arrays to TT. The UTC route retains both hops before normalization. |
| 28 | `Time.tdb` | G | [Repeated exposures](time-scales.md#repeated-exposures) from UTC, TAI, TT or TCG. Rust indexes exact date pairs. Astropy and ERFA evaluate the model at the geocenter or a single location. |
| 29 | `Time.jd` | P | [JD text output](time-scales.md#julian-dates-in-text-columns) with `out_subfmt="str"` or `"bytes"`. The default float result uses Astropy. |
| 30 | `Time.mjd` | G | [Single-pass float64 output](time-scales.md#modified-julian-dates) and [fixed decimal text](time-scales.md#julian-dates-in-text-columns) from ordinary two-part times. Astropy handles other subformats, masks and unsupported buffers. |
| 31 | `Time.to_value` | P | Guarded ISO/ISOT/YDAY strings and direct datetime64 counts for ≥256 finite ordinary values. [JD and MJD text](time-scales.md#julian-dates-in-text-columns) and float MJD have separate guards. |
| 32 | `Time.iso` | P | Same guarded formatting route; exact Unicode/precision/subformat checks, not an independent calendar implementation. |
| 33 | `Time.isot` | P | Same route, including leap-second and warning-count differential tests. |
| 34 | `Time.datetime64` | P | ERFA plus direct exact integer counts and inferred D/m/ns dtype; wrap/NaT and leap-error fallback/precision-state tests apply. |

## FITS and tables — 16 entries

[`HDUList.close`](fits-columns.md#keeping-columns-after-a-fits-file-closes) can
gather retained binary columns when a mapped table dies during close.
This related call sits outside the 103 listed entry points. File opening
and the decision to release a mapping stay with Astropy.

[FITS/Table state checks](../tests/test_compat.py) cover image update, metadata,
checksum/memmap reads, overwrite failure and ECSV roundtrips. Coordinate mixin
interoperability also has [adversarial checks](../tests/test_coordinates_extra.py).
The `fits_io`, `table`, grouped-reduction and imaging-pipeline cases exercise specific workflows;
reference I/O, column construction and registries do not become native because
a pipeline contains an accelerated stage. Local Table/QTable subclasses now
support guarded integer grouping, uniqueness and joins; see the
[table domain](table.md), [differential tests](../tests/test_table.py) and
[cross-module mixin fallback checks](../tests/test_integration_new.py). Guarded
segmented payload reductions also have a [separate domain](grouped-statistics.md)
and [differential/state tests](../tests/test_grouped.py); they do not independently
implement Quantity or masked aggregation.

Version 0.8 additionally offers the explicit
[`accelerate_tables(aggregate=True)` scope](accelerate-tables.md) for original
Astropy table classes. It reuses the existing grouping/reduction domains rather
than adding independent numerical implementations or extra inventory votes.
Its tests cover original class identity, descriptor restoration, context
ownership and grouped cache/metadata behavior. No common-function percentage
or downstream speed result follows from this additional route.

On Astropy 7.2.4 with NumPy 2.5.5, [grouping and unique selection](table.md#copying-grouped-rows)
use fewer intermediate copies for eligible unmasked numeric catalogs.
Single integer keys with long runs can avoid a row-sized permutation.
The [ZTF study](benchmarks/development247/REPORT.md) measures these changes
on existing entries 48 and 50. The inventory counts remain unchanged.

The 0.5 group/unique domain accepts one to eight distinct named boolean or
signed/unsigned integer columns, with integer widths 1/2/4/8 bytes and the
existing 4,096-row threshold. Encoding preserves full uint64 values without
float conversion; stable ordering keeps the first name primary and original
row order within equal tuples. Single-int64 grouping retains its earlier path.
Actual key masks, indices, custom/external keys and unsupported forms delegate.
In 0.7 joins also accept one to eight matching-kind/width integer/boolean keys,
shared or differently named, at 8,192 combined rows. Unique complete keys qualify;
linear duplicates additionally require NumPy 2.5.5 / Astropy 7.2.4, 64-bit intp
and the native ranked binding. No complete key may repeat on both sides.
Other versions/duplicate products retain reference matching. Snapshots protect
detached reads; original inputs and metadata must remain stable for the whole
public operation, including reference-backed column construction.
The expanded [multi-key differential tests](../tests/test_table_multikey.py)
are empirical evidence; the integer argument is not a machine proof and existing
state/class/storage gaps remain. The observed all-band source/band grouping is
eligible, with retained [0.5 measurements](benchmarks/multikey/results.md).
Those historical measurements do not measure the 0.7 join domain.
This domain expansion changes no inventory route count or
population-coverage claim.

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 35 | `io.fits.open` | P | [Lazy image layout and header reads](fits-images.md#opening-an-image-once), plus [general header parsing and checksums](fits-images.md). Astropy opens and manages the file. |
| 36 | `io.fits.getdata` | G | [Local unscaled images](benchmarks/development373/PROOF.md) use Rust for HDU selection and Astropy for mapping or copying the array. A separate scope can reuse private buffers for [pseudo-integer images](fits-images.md#private-fits-reads). |
| 37 | `io.fits.getheader` | G | [Local primary and first-extension headers](benchmarks/development370/PROOF.md). Rust checks the span and scans the cards. Astropy owns the editable Header, lazy values and other layouts. |
| 38 | `io.fits.writeto` | P | [Unsigned storage and checksums](fits-images.md) within Astropy serialization. |
| 39 | `io.fits.PrimaryHDU` | P | [Copy and strip a template header](benchmarks/development357/PROOF.md). Astropy owns HDU construction, verification and file output. |
| 40 | `BinTableHDU.from_columns` | P | [Bit packing and expansion](fits-bits.md) within the Astropy constructor. Variable-length, masked and scaled fields retain Astropy handling. |
| 41 | `HDUList.writeto` | P | Scoped writeback of eligible [Unicode](fits-text.md) and [bit](fits-bits.md) columns uses Rust. Astropy handles HDU composition and verification. |
| 42 | `Table.read` | G | [Fixed-width text, CDS and MRT](table.md#reading-fixed-width-catalogs), [scalar ECSV](ecsv.md), [selected FITS fields](fits-text.md) and [numeric Parquet vectors](table.md#parquet-catalogs) can use Rust. Parquet reads support [automatic format detection](benchmarks/development249/REPORT.md) and explicit selection. The separate packed light-curve API adds no Astropy entry. |
| 43 | `Table.write` | G | [ECSV export](ecsv.md) can use Rust on scalar columns, including masks. Astropy retains schema, mixins, streams and other formats. |
| 44 | `table.QTable` | P | [Structured arrays](table.md#copying-columns-from-structured-arrays), [numeric rows](../tests/test_table_rows.py) and [lists of individual angles](../tests/test_angle_lists.py) can use Rust. Astropy builds columns, handles units and owns mixin state. |
| 45 | `table.join` | G | Nonempty ordinary Tables, ≥8,192 combined rows, 1–8 named integer/bool keys with paired kind/width; shared names or keys_left/keys_right aliases. Unique tuples or version-gated linear duplicates; many-to-many, QTable, custom info and unsupported mixins delegate. See the table contract for exact order/state guards. |
| 46 | `table.vstack` | G | [Numeric columns with mixed byte orders and two-part time columns](stacking.md), including Gammapy. Astropy handles schema fallback and table metadata. [Tests](../tests/test_vstack.py). |
| 47 | `table.hstack` | G | [Combine equal-length tables](benchmarks/development362/PROOF.md) with Rust naming and byte copies, including strided FITS records. |
| 48 | `Table.group_by` | G | Stable 1–8 distinct named boolean/signed/unsigned keys at ≥4,096 rows; integer widths 1/2/4/8, full uint64, first-name priority and stable ties. Original dtype/metadata/group construction; actual key masks, indices, custom/external keys and unsupported mixins delegate. |
| 49 | `Table.groups.aggregate` | G | Guarded median/std/var/min/max and [MAD and robust scatter](grouped-statistics.md#robust-scatter) for ordinary 1D float64/float32 columns, ≥128 groups of 1–4096 rows. [Sigma-clipped mean, median and standard deviation](grouped-statistics.md#sigma-clipped-statistics) and [masked and NaN-aware callbacks](grouped-statistics.md#missing-visits) have separate guards. Quantity, custom columns and custom callbacks delegate. Ordinary sum/mean use Astropy's compiled path. |
| 50 | `table.unique` | G | Same 1–8-key integer/boolean grouping domain, with first/last/none selection; keys=None qualifies only if all columns meet it. Reference argument-state effects and unsupported forms delegate. |

## WCS — 7 entries

The public WCS is a local subclass. Rust can prepare selected image headers
and SIP coefficients. Astropy and WCSLIB still interpret the core keywords,
manage metadata and apply distortions. Bounded ordinary 2D
RA/DEC TAN vector operations now use fused Rust geometry. The
[WCS contract](wcs.md) and [differential tests](../tests/test_wcs.py) include
mutable state, raw angle outputs, exact errors, distortion fallback and the
reference's origin-0 caller-buffer roundtrip side effect. This is a restricted
new numerical path, not a replacement for WCSLIB's complete projection engine.
`rastropy.wcs.wcs.WCS` exposes the same local class as the package; other names
continue forwarding to original Astropy objects.

With ordinary Astropy WCS objects the [optional reuse scope](wcs-reuse.md)
also serves repeated TAN and SIN grids from a Rust cache of exact WCSLIB
results. This is another route through entries 52–55. The entry counts
stay the same.

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 51 | `wcs.WCS(...)` | P | [Header preparation](benchmarks/development304/README.md) for standard 2D TAN, SIN and TAN-SIP images. Both core WCSLIB parses and Astropy's Sip object remain. |
| 52 | `WCS.all_pix2world` | G |≥8,192 finite float64 points, standard 2D TAN/degree geometry, bounded linear scales and field; per-call current WCSLIB coefficients. Sensitive/projection/distortion cases delegate. |
| 53 | `WCS.all_world2pix` | G | Corresponding guarded inverse with stricter minimum-scale domain; SIP iteration and NoConvergence state remain reference. |
| 54 | `WCS.pixel_to_world` | P | Inherited high-level object construction can consume a guarded native TAN value transform; reference coordinate classes preserved. |
| 55 | `WCS.world_to_pixel` | P | Inherited coordinate handling can use the native inverse; high-level and cross-module checks apply. |
| 56 | `WCS.celestial` | P | [Rust metadata selection or frame copying](benchmarks/development360/PROOF.md) for ordinary WCS objects. WCSLIB selects the axes. |
| 57 | `wcs.utils.proj_plane_pixel_scales` | G | [Projected column norms](benchmarks/development360/PROOF.md) for two to four axes with bounded float64 coefficients. WCSLIB still normalizes the matrix. |

## Statistics — 12 entries

[Statistics contract](statistics.md) and [differential tests](../tests/test_stats.py)
cover finite float64 data, clipping state, input immutability, exact masks/selected
values, scalar promotion, bounds, reductions and conservative threshold fallback.
Full representable-input classification equivalence remains an explicit proof
obligation. [Scoped class-based clipping](sigma-clip.md) has a separate
[state and storage suite](../tests/test_sigma_scope.py) and additional
[float32 and Quantity checks](../tests/test_quantity_clip.py). The
[robust estimator wrappers](../src/rastropy/stats/robust.py) and
[robust differential tests](../tests/test_robust.py) now cover four more guarded
operations; their decision/error guards do not establish a formal global proof.
[Histogram tests](../tests/test_histogram.py) and the [histogram contract](histogram.md)
separately require exact counts/edge bytes and callback/protocol preservation.

| # | Entry point | Route | Native domain / evidence / remaining gap |
| --- | --- | --- | --- |
| 58 | `stats.median_absolute_deviation` | G | Finite C-contiguous float64, N≥256; global reduction or one integer axis of length≥64; no custom reducer. Exact differential-value checks. |
| 59 | `stats.mad_std` | G | Same MAD domain and reference scale factor. [Grouped light curves](benchmarks/development241/REPORT.md) have a separate path for the default callback. |
| 60 | `stats.sigma_clip` | G | Global mean or median with std or MAD. Includes guarded float32, float64 and [Quantity cases](sigma-clip.md). [Leading-axis mean/std](sigma-clip.md#exposure-stacks) includes three one-pass NumPy callback pairs. |
| 61 | `stats.sigma_clipped_stats` | G | Global clipping without mask or mask_value, allowed integer ddof and sufficient survivors. For individual calls, float32 and Quantity results use the original final reducers. [Grouped calls](grouped-statistics.md#sigma-clipped-statistics) have a separate native path. [Leading-axis float64 summaries](exposure-reductions.md) can fuse named mean or median clipping, std or MAD scale and all three final statistics. |
| 62 | `stats.SigmaClip` | P | [Original class scope](sigma-clip.md) covers global clipping on ordinary or masked floats and eligible Quantities, and [image stacks](benchmarks/development242/REPORT.md). Astropy handles the public call. |
| 63 | `stats.SigmaClippedStats` | P | The constructor can use scoped global or stack clipping. [Five summary methods](exposure-reductions.md) have leading-axis reductions within the scope. |
| 64 | `stats.biweight_location` | G | [Dense axes and grouped callbacks](robust-statistics.md#batches) plus global float64, N≥256, bounded tuning/center/magnitude; numerical guard selects reference for ambiguous cases. |
| 65 | `stats.biweight_scale` | G | Same bounded robust-estimator family; supported sample-size option and reference-compatible scale conversion. |
| 66 | `stats.biweight_midvariance` | G | Global float64 and guarded [batch reductions](robust-statistics.md#batches). Unsupported axes, masks and reducers retain reference behavior. |
| 67 | `stats.bayesian_blocks` | G | Events fitness, 32–2,000,000 input points with supported priors/counts; reference input/prior preparation plus native dynamic programming. Ambiguous partitions and other fitness models delegate. |
| 68 | `stats.histogram` | G | Uniform unweighted counts against reference edges, builtin 1–4096 bins, finite float64 N≥16,384. Named blocks can compose existing DP; weights/density arithmetic and other rules remain reference. |
| 69 | `stats.calculate_bin_edges` | P | Numeric/Scott/Freedman/Knuth edges remain reference; eligible named blocks compose guarded Bayesian selection, retaining range endpoints and exact edge bytes. |

## Convolution — 5 entries

[Convolution contract](convolution.md) and
[differential tests](../tests/test_convolution.py) cover boundary modes, output
dtypes, input/kernel/mask state, weighted NaN interpolation, normalization,
warning/failure fallback and an independent tap-by-tap oracle. The FFT
implementation of `convolve` uses a tolerance for rounding. The separate
`convolve_fft` callback checks byte equality against Astropy on the same host.

| # | Entry point | Route | Native domain / evidence / remaining gap |
| --- | --- | --- | --- |
| 70 | `convolution.convolve` | G | Real 1D–3D arrays, odd kernels with ≥81 elements and array×kernel work≥2,000,000; finite signed/Ricker filters use L1/condition guards. NaN interpolation remains nonnegative-only; explicit filling can use signed kernels. |
| 71 | `convolution.convolve_fft` | G | [Repeated 2D images](benchmarks/development315/PROOF.md) with matching kernel and missing pixels. Rust checks and packs each plane. Astropy prepares the spectrum and weights. NumPy transforms each new image. |
| 72 | `convolution.Gaussian2DKernel` | P | [Scoped pixel integration](convolution.md#integrated-gaussians) can use Rust for the initial nested quadrature. Astropy retains construction and normalization. |
| 73 | `convolution.Gaussian1DKernel` | P | [Scoped bin integration](convolution.md#integrated-gaussians) uses the same panel rule. Adaptive integration and the default center sampling remain with the original libraries. |
| 74 | `convolution.interpolate_replace_nans` | G | [Sparse direct interpolation](convolution.md#interpolating-missing-pixels) for plain float32/64 spectra, images and cubes with supported nonnegative kernels. Other callbacks use Astropy. |

## Cosmology — 12 entries

[Cosmology domain/proof contract](cosmology.md),
[differential tests](../tests/test_cosmology.py), and the
[seeded candidate-domain scan](scan_cosmology.py) distinguish fixed-order
quadrature, reference integration and unresolved uniform error bounds. General
radiation-free Lambda-CDM retains Astropy's existing analytical optimizations.
The opt-in [original-object scope](original-cosmology.md) now reaches original
`FlatLambdaCDM` vector calls and certified ordinary unitless Columns in distance
calls. It preserves original model/class identities, retains unsupported calls,
and has an explicit finite numerical/selected-state contract. It adds no
prevalence, whole-project or speed qualification to these rows.
[Development209 evidence](benchmarks/development209/REPORT.md) retains the
working-tree checks, full-lifecycle benchmark matrices and rejected controls.
The flat-model integrals above require at least 32 outputs and
additional physical parameter and warning-policy guards. The
[separate scope for the original LambdaCDM class](benchmarks/development366/PROOF.md)
can handle redshift zero and values in [10⁻⁹, 6].

| # | Entry point | Route | Native domain / evidence / remaining gap |
| --- | --- | --- | --- |
| 75 | `FlatwCDM.comoving_distance` | G | Radiation-free flat constant-w parameter box; fixed 48-node Rust quadrature, tested units/shapes/errors/identities. Other models/redshifts delegate. |
| 76 | `FlatLambdaCDM.comoving_distance` | G | Bounded radiation/massless/massive-neutrino models; Astropy physical coefficients and neutrino fit retained. |
| 77 | `FlatLambdaCDM.lookback_time` | G | Same radiation-aware model box and redshift domain. |
| 78 | `FlatLambdaCDM.age` | P | Exact physical tuples of eight bundled realizations only: one Astropy scalar age(0) anchor plus vector native lookback. General ages remain reference because separate adaptive integration can differ observably. |
| 79 | `cosmology.Planck18` | P | Local accelerated realization object with copied reference parameters/metadata; exact identity differs. Deep realizations/default-cosmology lookup remain reference objects. |
| 80 | `FLRW.luminosity_distance` | P | Astropy uses the eligible line-of-sight integral from the subclass or original-class scope. |
| 81 | `FLRW.angular_diameter_distance` | P | Same derived-distance qualification; scalar and unsupported domains delegate. |
| 82 | `FLRW.comoving_volume` | P | Inherited geometry around native distance where eligible; cubic error amplification has its own tolerance. |
| 83 | `FLRW.distmod` | P | Inherited units/logarithm around eligible native luminosity distance. |
| 84 | `FLRW.differential_comoving_volume` | P | Inherited expansion/distance composition; not a new independent native kernel. |
| 85 | `cosmology.z_at_value` | P | [Batched Brent](cosmology-brent.md) uses guarded Rust forward evaluations for eligible arrays. Scalar calls delegate. The [128-target check](benchmarks/development227/raw/inverse-contract.log) passed the numerical tolerance and showed nonzero differences. |
| 86 | `cosmology.LambdaCDM` | P | [Curved distances](cosmology.md#curved-lambdacdm-distances) can batch comoving, lookback and absorption integrals. Analytic and longer adaptive paths stay with Astropy. |

## Modeling — 6 entries

Astropy owns the modeling objects and fitters. The [import tests](../tests/test_compat.py)
check module identity. The [polynomial tests](../tests/test_polynomial_fits.py)
compare fitted parameters, covariance, solver state, failures and fallbacks.
The three partial rows for polynomial fitting share one Jacobian kernel.

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 87 | `modeling.models.Gaussian1D` | P | [Scoped line evaluation and analytic derivatives](gaussians.md#spectral-lines) for contiguous binary64 coordinates. Astropy handles model construction, units, constraints and fitting. |
| 88 | `modeling.models.Gaussian2D` | P | [Guarded evaluation](gaussians.md) on dense grids, with construction and fitting still performed by Astropy. |
| 89 | `modeling.models.Polynomial1D` | P | Original model with a [scoped Jacobian, basis and Horner evaluation](polynomial-fits.md). Astropy retains parameter handling and domain mapping. |
| 90 | `modeling.fitting.LevMarLSQFitter` | P | Guarded polynomial Jacobian. Astropy retains the optimizer, diagnostics and constraint handling. |
| 91 | `modeling.fitting.LinearLSQFitter` | P | [Direct basis matrices](benchmarks/development316/PROOF.md) for four polynomial families. Astropy handles weights, masks, constraints, solver selection and diagnostics. |
| 92 | `modeling.fitting.TRFLSQFitter` | P | Guarded polynomial Jacobian. [Specutils and solar fits](benchmarks/development268/REPORT.md) retain the original solver. |

## NDData and image utilities — 5 entries

The local namespace and its `blocks` submodule export two guarded functions.
The [second operation, `block_replicate`](image-blocks.md), is outside this
fixed inventory. The NDData classes, uncertainty machinery, I/O and
`reshape_as_blocks` retain their original Astropy identities.

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 93 | `nddata.NDData` | R | Reference container; no independent state machine. |
| 94 | `CCDData.read` | P | [FITS headers and image loading](fits-images.md). Astropy handles units, WCS, masks and uncertainties. |
| 95 | `CCDData.write` | P | [FITS image writes](fits-images.md) under the existing CCDData writer, including optional checksums. |
| 96 | `nddata.Cutout2D` | P | [Scoped interval geometry](benchmarks/development302/REPORT.md) for positive 2D shapes. Astropy owns copying, WCS updates and errors. [WCS copy measurements](benchmarks/development255/REPORT.md) include event-centered cutouts. |
| 97 | `nddata.block_reduce` | G | [Binning and mask propagation](benchmarks/development227/REPORT.md) on eligible numeric arrays. Custom functions, unsupported layouts and some floating reductions delegate. |

The separate [development208 spatial median experiment](benchmarks/development208/REPORT.md)
reaches two SciPy median calls in the selected original CCDProc recipe. Its
isolated binding, scoped adapter, source argument and scale measurements add no
production API route or workflow-coverage vote. `CCDData` I/O remains forwarded.

## Time series and period searches — 6 entries

Astropy owns the time-series containers and periodogram classes.
The original classes can use guarded downsampling, Lomb–Scargle and
box least squares paths. The Lomb–Scargle constructor itself is unchanged.
Method and class rows that share a kernel supply one piece of performance
evidence. See the [observed searches](benchmarks/development237/REPORT.md).

| # | Entry point | Route | Evidence and outstanding work |
| --- | --- | --- | --- |
| 98 | `timeseries.TimeSeries` | P | [Chronological time index](benchmarks/development303/PROOF.md) during construction via `accelerate_time_order()`. Astropy retains the container and metadata. |
| 99 | `timeseries.BinnedTimeSeries` | P | Same guarded order check during bin-start indexing. Astropy retains bin semantics, column and index state. |
| 100 | `timeseries.aggregate_downsample` | P | Original bins/classes with guarded gap/index and explicit reductions; current `accelerate_binning_pipeline(mean=True)` adds default-mean preparation. [Contract](default-mean.md). Historical201/202 evidence is separate; 204 adds typed/integer-SIMD mapping ; development205 repairs extra input-bootstrap state and adds 16 cold-process regressions. Current core750pass/1strict-state failure; private allocation experiments remain diagnostic. [Production evidence](benchmarks/development205/REPORT.md); [development207 specialization](benchmarks/development207/REPORT.md) and [development206 history](benchmarks/development206/REPORT.md) add no production API or coverage vote. |
| 101 | `timeseries.LombScargle` | P | Original class with [scoped power and autopower](lomb-scargle.md). Model selection, fit diagnostics and false-alarm estimates remain upstream. |
| 102 | `LombScargle.power` | G | [Regular-grid interpolation and multi-harmonic systems](lomb-scargle.md). Other methods delegate. [Differential tests](../tests/test_lomb_scargle.py). |
| 103 | `BoxLeastSquares.power` | G | [Opt-in fast likelihood and SNR searches](transit-search.md) on bounded grids with the original class. Includes Kepler-69 replay. Slow method delegates. |

## Evidence-driven next priorities

The original `units`, UTC/TAI `time`, table filter/sort and `fits_io` workflows
still contain reference operations. Bounded WCS TAN transforms, time string
assembly and integer table indexing now have separate native domains; this does
not accelerate every operation in those namespaces. Compare source-attributed
[recorded experiments](benchmarks/results.md) under the
[measurement contract](benchmarks.md), keeping older snapshots separate from
the current implementation. These are concrete categories in a selected corpus,
not weights for the astronomy population.

1. Profile those complete workflows before selecting more APIs. Establish how
   much time is unit dispatch/allocation, time-scale conversion, table sorting
   and copying, checksum/byte-order processing, and WCS wrapper versus compiled
   projection. Calling the same optimized reference routine from Rust would not
   establish new acceleration.
2. Evaluate shared intermediate representations and fewer copies across a
   pipeline. Preserve units, table metadata/masks/order, FITS scaling/checksums,
   time precision/leap seconds and WCS errors. Disk bandwidth, existing compiled
   code and unchanged stages constrain possible end-to-end gains.
3. Add representative join/group/crossmatch, spectral/model-fitting, CCD
   uncertainty and period-search workloads before ranking those unmeasured
   categories. Dataset density, missingness, sampling, units and user-required
   tolerances can change which work matters.
4. Expand native domains only where the runtime profile, differential tests and
   whole-workflow measurements justify it. Keep unsupported classes, numerical
   boundary guards and reference work visibly attributed; a fallback export is
   never evidence of an independent implementation.
5. Build a versioned, held-out workflow corpus with an explicit sampling and
   weighting method. Only then estimate workflow coverage and the fraction
   meeting 100×, including uncertainty and hardware conditions. This inventory
   improves planning; it does not replace that completion criterion.


The current strict benchmark gate compares integer/bool/unsigned leaves exactly;
it does not use floating allclose for catalog identifiers. The
[0.3 strict integer replay](benchmarks/catalog/strict_integer_replay.json)
supplements the six historical wide-ID fixtures without rewriting their timing
or source records. Fresh per-version benchmark evidence remains necessary for
new grouped reductions, datetime64 counts, signed filters and histogram routes.
Native output capsule storage, local classes/format proxies and restored-class
serialization gaps remain documented in the [parity contract](parity.md).
