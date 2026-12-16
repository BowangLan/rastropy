# Short transit windows in four ZTF fields

The [K2 white dwarf study](https://doi.org/10.1093/mnras/stx3068)
motivates a computational question. Can we afford minute-scale transit
windows when observations are sparse? Test this separately from the
[Lightkurve and original ZTF runs](METHOD.md). No change to the selected
project population. This sample tests generalization to new light curves
and a different search grid. It does not reproduce the paper or estimate
the occurrence of planets.

## Frozen inputs

Use the [Gaia EDR3 white dwarf candidate catalogue](https://doi.org/10.1093/mnras/stab2672)
of Gentile Fusillo et al. via [VizieR](https://vizier.cfa.harvard.edu/viz-bin/VizieR?-source=J%2FMNRAS%2F508%2F3877).
The [preparation code](candidates.py) queries two sky regions for
`Pwd >= 0.75`. It hashes the 3,337 sorted rows after parsing, excluding
variable service headers. Approximate positions five years after J2016
using proper motion offsets, without parallax or radial velocity.
Select ZTF DR24 r-band objects with at least 64 [valid visits](../../../benchmarks/ztf.py)
from four [pinned Parquet files](../../../benchmarks/index_lookup.py).
These files exclude the original transit survey's part 558.

Associate each ZTF object with its nearest candidate within one arcsecond
(strict). Keep the closest counterpart per candidate, breaking ties by
ZTF identifier. The [manifest](targets.json) records the hash of all
304 associations, including the digest of each series. Within each part
take the first 16 by ascending Gaia identifier. Interleave parts 385,
386, 557, 605. Require exact identifiers, visit counts and bytes before
timing. This convenience sample is position dependent. The associations
are approximate and the selected objects need not be white dwarfs.

## Measurement

The [plain Astropy example](../../../examples/short_transits.py) searches
512 geometrically spaced trial periods from 1 to 40 days, widths of
2, 4, 8, 16 and 32 minutes, and oversampling 10. The
[Astropy guide](https://docs.astropy.org/en/stable/timeseries/bls.html)
describes how trial grids and transit durations affect sensitivity.
This deliberately coarse period grid tests the cost of narrow windows.
A peak with only a few in-window observations is particularly vulnerable
to outliers and aliases. These are timing inputs, never detections.

| Prefix | Visits | Period trials | Reference windows |
|---:|---:|---:|---:|
| 4 | 307 | 2,048 | 780,391,520 |
| 16 | 1,266 | 8,192 | 3,121,566,080 |
| 64 | 5,194 | 32,768 | 12,486,264,320 |

Use the same [controls, endpoints and interval rules](METHOD.md) as the
original survey. The [driver](holdout.py) runs one validation round and
eight balanced rounds per prefix with the [notebook schedule](../development275/schedule.py).
Time magnitude and uncertainty conversion through both fitted products
including scope entry and exit. Exclude data downloads, matching, NPZ
loading, imports, process launch, validation and ECSV formatting. Check
every periodogram field, peak, mask, model, input, warning, dispatch
and binding restoration in each process. Compare within a host. Retain
all rounds. A local four-object smoke check verified that the example
ran before the paired experiment. No sample selection used timings.

Run the [public job](../../../.github/workflows/short-transits.yml)
in a fresh full Linux checkout with uv, Rust, Python 3, unzip and curl.

```sh
out=$(mktemp -d)
bash docs/benchmarks/development283/holdout.sh "$out"
.venv/bin/python examples/short_transits.py "$out/selected.npz" --count 4
```

Set `CACHE` to reuse verified source files. The manifest check fails on
source drift. VizieR and ZTF remain external availability dependencies.
Credit goes to Gaia, the catalogue authors, CDS/VizieR and the Zwicky
Transient Facility via IRSA. Only identifiers and checksums are archived.
