# Which workflows count

The [Astropy user guide](https://docs.astropy.org/en/stable/index_user_docs.html)
describes operations. The [Astropy project paper](https://arxiv.org/abs/2206.14220)
describes the community and ecosystem. Neither measures how frequently
astronomers execute complete tasks. The [working mix](../../workflow-mix.md)
therefore uses ten public projects with one vote per project. It includes
image calibration, photometry, spectroscopy, time series, planning,
high-energy and solar analysis, reprojection, catalog work and cosmology.
Each recipe has to satisfy the existing correctness and full-workflow
timing conditions. A microbenchmark or a second size of a successful
task does not add another vote.

## Why run this survey calculation

[IRSA](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/) publishes the
ZTF DR24 light-curve data used here. The [Mon R2 study](https://doi.org/10.3847/1538-3881/ad2fb0)
uses photometric variability and a minimum number of observations.
The [ZTF and Gaia study](https://par.nsf.gov/servlets/purl/10275228#page=5)
includes standard deviation as a variability metric. We constructed a
calculation from [grouped table operations](https://docs.astropy.org/en/stable/table/operations.html)
and [clipped statistics](https://docs.astropy.org/en/stable/api/astropy.stats.sigma_clipped_stats.html).
We chose the 100-visit minimum and 0.10 mag cut. This experiment measures
an operation on actual survey data. It does not reproduce either paper,
calibrate the cut for discovery, or estimate the fraction of astronomers
using this callback.

In the [source check](raw/incidence.json) of [ten pinned releases](../development229/releases.json),
1,089 Python files contain 11 calls spelled `sigma_clip` and five
spelled `group_by`. The [scanner](incidence.py) found zero direct calls
spelled `sigma_clipped_stats` or `.groups.aggregate(...)`. For instance,
Photutils uses sigma clipping for backgrounds and aperture data.
Names can be unrelated methods, and passing a callback as a value does
not require a call expression. The syntax check cannot establish
usage frequency. The absence of this exact expression is a reason
to keep this study separate from full downstream project replays.

## Compatibility sample

The [public-source study](../development229/SURVEY.md) used a narrower
set of 1,060 modules and resolved direct Astropy calls. The two scans
differ in exclusions and in how they recognize a call. For that study's
2,848 sites and 260 names, rank names first by number of projects,
then sites, then name. Stop at the first prefix spanning 90% of sites
and include ties. The same [selection](recurrence.py) yields 107
names with 2,581 sites (90.6%). This is a reproducible test-selection
rule. Neither the 80–90% API goal nor the 90% performance goal can be
inferred from this percentage.

| Check on this wheel | Count |
|---|---:|
| Distinct direct names sampled | 107 |
| Sampled names sharing the original Astropy object | 90 |
| Sampled names resolved to a different object | 17 |
| Comparisons, automatic and reference modes | 214 |
| Total tests across four suites including auxiliary checks | 228 |
| Full project speed votes from this study | 0 |

[The saved results](raw/recurrence.json) match each test name to a
selected symbol and mode. Some tests exercise failures. These are
chosen examples, not the execution of 2,581 source statements. A distinct
wrapper can also delegate a call. The [103-endpoint engineering inventory](../../api-inventory.md)
uses a different denominator and includes partial and reference paths.
The [project ledger](../../workflow-replay/execution-status.json)
records the broader objective. Current evidence does not support a
100× speedup for nine of ten projects or 90% of astronomers.
