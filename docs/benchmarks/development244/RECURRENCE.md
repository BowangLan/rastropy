# How much of the public-code sample did we exercise?

We compared **all 85 names used directly by at least two of ten projects**
in automatic and reference modes on this wheel. All 170 comparisons passed.
The examples cover specific calls. They do not estimate how frequently
those APIs reach Rust, or how many astronomers' workflows run faster.

## Selecting the sample

The [Astropy user guide](https://docs.astropy.org/en/stable/index_user_docs.html)
identifies the core areas, and the [Astropy project paper](https://arxiv.org/abs/2206.14220)
places the package in its broader software ecosystem. The [public source
survey](../development229/SURVEY.md) scanned 1,060 Python files from
[ten pinned releases](../development229/releases.json). Its
[ranking and source references](../development229/raw/calls.json)
include 2,848 direct call sites for 260 names. The 85 recurring names
account for 2,244 sites, or 78.8% of these sites. This is a count of
spellings in selected Python modules. It omits many instance methods,
calls through dynamic aliases, notebooks, compiled code and data scale.

The [AAS announcement](https://aas.org/posts/news/2025/03/first-astropy-user-survey-now-open)
invites participation in a user survey. The [impact metrics](https://docs.astropy.org/en/latest/impact_health.html)
track citations and development activity. Neither source provides
per-workflow population weights. I did not locate a representative
public distribution of workflow frequencies. I kept the [engineering
sample](../../workflow-mix.md) at ten equally weighted projects, with
nine required for the target. A subroutine benchmark gets no project vote.

## What we ran

The [probe](surface.sh) tested installation of this wheel ahead of the
source tree. In the [base profile](raw/surface.json) three optional WCSAxes
names were unavailable in Astropy. The [extended profile](raw/extended.json)
resolved all 260 names. Of those, 227 share the Astropy callable or bound
method and 33 resolve to a different callable. Among the recurring 85,
70 are shared and 15 distinct. A shared class can have accelerated methods
inside a scope, and a distinct callable can delegate every tested case.

| Test source | Recurring names | Examples |
|---|---:|---|
| [Original subset](../development218/test_direct_calls.py) | 24 | Quantity views, leap seconds, FITS streams, coordinates, WCS and MAD |
| [Additional callable checks](../development229/test_consumers.py) | 7 | Tables, readers, pandas conversion, fixed clock, joins and block reduction |
| [Additional examples in this build](test_recurrent.py) | 54 | Table stacking, header mutation, registry cleanup, unit contexts, coordinate transforms, models, image cutouts and normalization |

The tests run in the default and forced-reference modes. The
[verification script](recurrence.py) joins test names in the three
[direct](raw/direct.xml), [consumer](raw/consumers.xml) and
[additional](raw/recurrent.xml) result files with the static ranking.
It rejects missing, duplicated, skipped or failed comparisons. The
[per-name mapping](raw/recurrence.json) identifies which test source
exercised each name. The total suite count also includes tests for the
static scan and the fixture inventory.

Selected observations include array bytes, dtype, shape, units,
mutation, warnings, exception classes and messages, generated FITS bytes,
closed file handles and registry behavior. Input examples are intentionally
small and synthetic. The download test uses a local file URI. The
earlier [fixture run](raw/setup/recurrent.log) and [registry run](raw/setup/registry.log)
record reference-side errors. The final coordinate example supplies frame
data, and format identification uses an existing local file. The test
removes each temporary transform and registry registration in a cleanup
block. No timing uses these examples.

[Run the same checks](REPRODUCE.md#recurrent-names-from-ten-public-source-releases)
or inspect the separate [103-entry engineering inventory](../../api-inventory.md).
Its entries and categories serve a different purpose. They cannot be
combined with this source ranking to estimate a population percentage.
