# Which calls are common enough to test?

The [Astropy user guide](https://docs.astropy.org/en/stable/index_user_docs.html)
describes the public functionality. The [Astropy project paper](https://arxiv.org/abs/2206.14220)
describes its scientific ecosystem. Neither gives a frequency distribution
for complete workflows. The [engineering panel](../../workflow-mix.md)
keeps one vote per project and requires nine of ten qualifying full replays.
Catalog ordering alone earns none. Its timing should never be extrapolated
to observing proposals, survey workloads or the population of astronomers.

## Selecting compatibility cases

The [static study](../development229/SURVEY.md) identifies 2,848 direct
call sites spelling 260 names in 1,060 Python files from [ten pinned source
distributions](../development229/releases.json). It excludes, among others,
test code, unresolvable aliases and ordinary instance methods. Name
frequency is a proxy for selecting examples. Static scans cannot see branch
frequencies, time spent, actual input types or the execution paths in
compiled code.

Follow the existing ranking by number of projects, then number of textual
sites, then name. Include the shortest prefix reaching 90% of sites,
retaining all names with a tied frequency at that boundary. The 105th
name reaches the threshold. Two more have seven sites each.

| Selection | Names | Sites | Original object | Different object |
|---|---:|---:|---:|---:|
| Seen in two or more projects | 85 | 2,244 | 70 | 15 |
| One project and at least seven sites | 22 | 337 | 20 | 2 |
| Selected | 107 | 2,581 | 90 | 17 |

[Synthetic or local-input examples](raw/recurrence.json) exercise these
names once per backend mode, with 214 matched comparisons. Ninety names
share the original Astropy object. A different object may wrap or subclass
the original. A passing example only establishes agreement on its assertions.
The 90.6% figure describes sites bearing a tested name. We neither executed
all 2,581 source lines nor showed native execution for 90.6% of calls.
A private graph method is exercised on its documented rejection path.
The constant example removes its temporary registration before the next
backend to compare warning behavior from the same initial state.

The underlying suites also include setup and auxiliary checks. The totals
of 61, 14, 109 and 44 overlap in purpose. See [the selection verifier](recurrence.py),
[earlier examples](../development218/test_direct_calls.py),
[consumer cases](../development229/test_consumers.py),
[recurrent calls](../development244/test_recurrent.py) and
[the 22 additional cases](test_tail.py). The inventory of [103 proposed
endpoints](../../api-inventory.md) has a separate definition.

## Sorting through downstream libraries

A [separate syntax scan](method_shapes.py) examines the very same
source files. It looks for any attribute call spelled `sort` or `argsort`.
It makes no inference about the receiver's type. Of [95 hits](raw/methods.json),
56 have unresolved argument expressions, 28 have no explicit keys, seven
take a literal string and four use multiple literal names. All four are
in [Lightkurve 2.6.0](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/search.py).
None of those counts constitutes a denominator for numeric Table sorts.

* [Lightkurve SearchResult](lightkurve_search.py) creates a display index,
  adds a year and priority, then sorts by six keys including author and
  mission. The [four synthetic offline cases](raw/lightkurve.json) use
  zero, one, 4,096 and 16,384 products. Empty results never sort.
  The three nonempty cases delegated and agreed on table identity, row
  order, columns, units, formats and captured warnings. This is a real
  consumer example in which the new sorter gives no acceleration.
* [Rubin Butler 29.0.1](https://github.com/lsst/daf_butler/blob/29.0.1/python/lsst/daf/butler/cli/utils.py#L1122-L1163)
  constructs a list dynamically and removes repeated names. Its
  [documented helper](https://pipelines.lsst.io/v/v29_0_1/py-api/lsst.daf.butler.cli.utils.sortAstropyTable.html)
  was called directly from the published package in a separate locked uv
  environment. The [18 paired cases](test_butler.py) exercise both
  Table and QTable with registry dimensions, including text and missing
  keys. Four call the helper on ZTF data with explicit primary keys and
  duplicate names. They exercise chronological, radix and ranked tie
  handling. The data comes from ZTF. This is an integration test of
  Butler's helper, independent of Rubin's science pipelines and data.
  Butler is additional evidence outside the frozen ten-project survey.

The [IRSA tutorial](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
explains the nested per-object time series that motivate the [benchmark](design.md).
Flattening preserves real light-curve order, which helps the run-based
algorithm. Spatial sorting and detector groups exercise different layouts.
No decoder, network request or plotting call is timed here.
