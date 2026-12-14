# Which downstream calls are represented?

The ten [public source releases](../development229/releases.json)
in the [direct-call survey](../development229/SURVEY.md) contain
2,848 recognized call sites for 260 Astropy names. The earlier
selection of 107 names covered 90.6% of these sites overall.
It covered 97.4% of Gammapy sites and 30.8% of lenstronomy sites.
The imbalance motivated 21 more [differential cases](../development256/test_project_calls.py).

The expanded set represents **2,659 sites (93.4%)** across these
ten releases. Each release has at least 90% of its recognized sites
represented. Each of the 128 names has a comparison in automatic
and forced-reference modes. The number of calls varies by test.
The checks cover selected arguments, with some tests of failures,
mutation, inverse operations and warnings. A site is counted when
its name has a test. We did not run the original code at every site.

| Project | All sites | Original 107 | Expanded 128 | Expanded share | Held-out sites covered | Held-out share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| astroplan | 101 | 92 | 92 | 91.1% | 59 | 58.4% |
| ccdproc | 45 | 37 | 42 | 93.3% | 23 | 51.1% |
| gammapy | 1041 | 1014 | 1014 | 97.4% | 944 | 90.7% |
| lenstronomy | 13 | 4 | 12 | 92.3% | 4 | 30.8% |
| lightkurve | 257 | 225 | 233 | 90.7% | 210 | 81.7% |
| photutils | 174 | 140 | 159 | 91.4% | 118 | 67.8% |
| reproject | 63 | 55 | 58 | 92.1% | 40 | 63.5% |
| spectral-cube | 262 | 239 | 239 | 91.2% | 171 | 65.3% |
| specutils | 294 | 255 | 267 | 90.8% | 203 | 69.0% |
| sunpy | 598 | 520 | 543 | 90.8% | 231 | 38.6% |

## How the sets were chosen

[The original selection](../../../checks/public_api/survey.py) ranks names by project count,
then by site count, including all ties when the prefix reaches 90% of
the total. The expanded selection starts with that set.
For each project independently, add names in descending order of
remaining site count until the project reaches 90%, keeping complete
ties. Take the union. Both selections use all the project data.

The last two columns ask a separate question. Leave one project
out, rerank using only the other nine and apply the original
90% rule with ties. How many sites in the omitted project have a
name on this hypothetical list? Across the ten omissions this
accounts for **2,003 of 2,848 sites (70.3%)**. Giving every project
equal weight yields **61.7%**, compared with 82.2% for the original
selection and 92.1% for the expanded selection on their own inputs.
Names unique to one project account for 604 sites. They cannot be
learned from the other nine by this method. The expanded set was
chosen after examining these gaps, so it provides no out-of-sample
coverage guarantee. See [individual results and omissions](../development256/raw/transfer.json).

## What is tested

The [public runner](../../../checks/public_api/README.md) reconstructs the
selection from recorded call locations and requires one successful
comparison per selected name in each of two backend modes.
The additions include time-independent cosmology, masks, CCD
reading, units, WCS slicing, models, coordinate frames and uncertainty
propagation. The cosmology comparison checks the local subclass
contract and sampled values separately. It allows class identity
to differ. Of 128 names, 109 resolve to shared objects or bound
methods and 19 to distinct objects in the extended environment.
Descriptors can produce distinct objects on lookup. Neither outcome
gives a speed estimate.

The recognizer requires static import bindings. It misses many
instance methods, dynamic calls and aliases. It can count dead code,
exceptions, decorators and constructors. Repeated loop executions
have no extra weight. This sample includes lenstronomy. The
[workflow benchmark](../../workflow-mix.md) uses a different project
list and asks about whole recipes. Neither sample establishes the
distribution of astronomers' work.
