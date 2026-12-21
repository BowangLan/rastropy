# What would an observer have seen?

[Summary](README.md) · [Study plan](METHOD.md) · [Per source](sources.csv) · [Per visit](visits.csv) · [All review counts and intervals](review.json)

A report means one opportunity to review a source. Checking a report can take different amounts of time. The counts below give no estimate of staff hours. A source matches if at least one report falls within 90 days of its reference date, inclusive. Multiple reports near the date still count as one matched source.

## 582 catalog hosts

| Baseline | Reports sent | Total | Sources | Repeats | Near date | Matched sources |
|---|---|---:|---:|---:|---:|---:|
| Bayesian Blocks | Every flag | 1,180 | 236 | 944 | 227 | 203 |
| Bayesian Blocks | Start and rise | 351 | 236 | 115 | 140 | 140 |
| Bayesian Blocks | Episode start | 248 | 236 | 12 | 83 | 83 |
| Bayesian Blocks | First per source | 236 | 236 | 0 | 82 | 82 |
| One group | Every flag | 258 | 216 | 42 | 100 | 100 |
| One group | Start and rise | 257 | 216 | 41 | 100 | 100 |
| One group | Episode start | 219 | 216 | 3 | 79 | 79 |
| One group | First per source | 216 | 216 | 0 | 77 | 77 |

### How many reports and date matches were lost?

Each row compares with every flag under the **same** baseline. Intervals use 10,000 paired resamples of 582 source positions.

| Baseline | Reports sent | Reviews saved [95% interval] | Matches lost [95% interval] |
|---|---|---:|---:|
| Bayesian Blocks | Start and rise | 829 [711 to 954] | 63 [49 to 78] |
| Bayesian Blocks | Episode start | 932 [798 to 1,073] | 120 [101 to 139] |
| Bayesian Blocks | First per source | 944 [809 to 1,086] | 121 [102 to 140] |
| One group | Start and rise | 1 [0 to 3] | 0 [0 to 0] |
| One group | Episode start | 39 [27 to 52] | 21 [12 to 30] |
| One group | First per source | 42 [30 to 55] | 23 [14 to 33] |

## 582 neighboring field sources

| Baseline | Reports sent | Total | Sources | Repeats | Near date | Matched sources |
|---|---|---:|---:|---:|---:|---:|
| Bayesian Blocks | Every flag | 1 | 1 | 0 | 0 | 0 |
| Bayesian Blocks | Start and rise | 1 | 1 | 0 | 0 | 0 |
| Bayesian Blocks | Episode start | 1 | 1 | 0 | 0 | 0 |
| Bayesian Blocks | First per source | 1 | 1 | 0 | 0 | 0 |
| One group | Every flag | 0 | 0 | 0 | 0 | 0 |
| One group | Start and rise | 0 | 0 | 0 | 0 | 0 |
| One group | Episode start | 0 | 0 | 0 | 0 | 0 |
| One group | First per source | 0 | 0 | 0 | 0 | 0 |

The paired host supplies the reference date. No intrinsic label is known for the neighboring source. The one observed field flag occurred on source 114089197.

## Simulated 90-day increase of 50% in both bands

We credit only a new flag that also generates a report on the first affected visit. The conditional denominator includes starts with that visit and at least two earlier visits. Loss is measured in percentage points (pp) relative to reporting every flag.

| Baseline | Reports sent | All starts | Enough history | Loss over all starts, pp [95% interval] |
|---|---|---:|---:|---:|
| Bayesian Blocks | Every flag | 8.95208% | 80.26799% | 0.00000 [0.00000 to 0.00000] |
| Bayesian Blocks | Start and rise | 8.95208% | 80.26799% | 0.00000 [0.00000 to 0.00000] |
| Bayesian Blocks | Episode start | 8.94876% | 80.23820% | 0.00332 [0.00000 to 0.00997] |
| Bayesian Blocks | First per source | 8.93547% | 80.11906% | 0.01661 [0.00000 to 0.04983] |
| One group | Every flag | 8.92882% | 80.05948% | 0.00000 [0.00000 to 0.00000] |
| One group | Start and rise | 8.92882% | 80.05948% | 0.00000 [0.00000 to 0.00000] |
| One group | Episode start | 8.92882% | 80.05948% | 0.00000 [0.00000 to 0.00000] |
| One group | First per source | 8.92882% | 80.05948% | 0.00000 [0.00000 to 0.00000] |

## All 49 simulated pulse settings

Each entry gives the percentage of all starts that trigger a new report at the first affected visit. The four rightmost columns use Bayesian Blocks. Reporting rules make no difference to the single-group baseline here because the unmodified field observations never flagged with it.

| Days | Increase | One group | Every flag | Start and rise | Episode start | First per source |
|---:|---|---:|---:|---:|---:|---:|
| 30 | +25% | 0.72215% | 0.73308% | 0.73198% | 0.73198% | 0.73198% |
| 30 | +50% | 2.96836% | 2.97601% | 2.97601% | 2.97492% | 2.97055% |
| 30 | +100% | 3.69600% | 3.69491% | 3.69491% | 3.69382% | 3.67851% |
| 30 | 4× error | 0.05576% | 0.05904% | 0.05904% | 0.05904% | 0.05904% |
| 30 | 8× error | 1.86226% | 1.88959% | 1.88850% | 1.88850% | 1.88850% |
| 30 | W1 only +50% | 0.00109% | 0.00219% | 0.00219% | 0.00219% | 0.00219% |
| 30 | W2 only +50% | 0.00547% | 0.01531% | 0.01531% | 0.01531% | 0.01531% |
| 90 | +25% | 2.18034% | 2.21356% | 2.21024% | 2.21024% | 2.21024% |
| 90 | +50% | 8.92882% | 8.95208% | 8.95208% | 8.94876% | 8.93547% |
| 90 | +100% | 11.11952% | 11.11620% | 11.11620% | 11.11287% | 11.06637% |
| 90 | 4× error | 0.16942% | 0.17939% | 0.17939% | 0.17939% | 0.17939% |
| 90 | 8× error | 5.60419% | 5.68724% | 5.68392% | 5.68392% | 5.68392% |
| 90 | W1 only +50% | 0.00332% | 0.00664% | 0.00664% | 0.00664% | 0.00664% |
| 90 | W2 only +50% | 0.01661% | 0.04651% | 0.04651% | 0.04651% | 0.04651% |
| 180 | +25% | 4.21455% | 4.27917% | 4.27242% | 4.27242% | 4.27242% |
| 180 | +50% | 17.31072% | 17.35668% | 17.35668% | 17.34993% | 17.32308% |
| 180 | +100% | 21.56590% | 21.55912% | 21.55912% | 21.55237% | 21.46382% |
| 180 | 4× error | 0.34320% | 0.36308% | 0.36308% | 0.36308% | 0.36308% |
| 180 | 8× error | 10.92328% | 11.08897% | 11.08222% | 11.08222% | 11.08222% |
| 180 | W1 only +50% | 0.00677% | 0.00948% | 0.00948% | 0.00948% | 0.00948% |
| 180 | W2 only +50% | 0.03387% | 0.09399% | 0.09399% | 0.09399% | 0.09399% |
| 270 | +25% | 4.59860% | 4.66641% | 4.65952% | 4.65952% | 4.65952% |
| 270 | +50% | 19.41565% | 19.46511% | 19.46511% | 19.45822% | 19.42871% |
| 270 | +100% | 24.40448% | 24.39757% | 24.39757% | 24.39068% | 24.29920% |
| 270 | 4× error | 0.44296% | 0.46430% | 0.46430% | 0.46430% | 0.46430% |
| 270 | 8× error | 12.66758% | 12.84556% | 12.83867% | 12.83867% | 12.83867% |
| 270 | W1 only +50% | 0.00692% | 0.00736% | 0.00736% | 0.00736% | 0.00736% |
| 270 | W2 only +50% | 0.04842% | 0.11229% | 0.11229% | 0.11229% | 0.11229% |
| 365 | +25% | 4.80116% | 4.87044% | 4.86340% | 4.86340% | 4.86340% |
| 365 | +50% | 20.72146% | 20.77199% | 20.77199% | 20.76496% | 20.73480% |
| 365 | +100% | 26.29188% | 26.28482% | 26.28482% | 26.27778% | 26.18804% |
| 365 | 4× error | 0.54522% | 0.56703% | 0.56703% | 0.56703% | 0.56703% |
| 365 | 8× error | 13.99381% | 14.17565% | 14.16861% | 14.16861% | 14.16861% |
| 365 | W1 only +50% | 0.00707% | 0.00635% | 0.00635% | 0.00635% | 0.00635% |
| 365 | W2 only +50% | 0.06438% | 0.12964% | 0.12964% | 0.12964% | 0.12964% |
| 540 | +25% | 5.22207% | 5.29423% | 5.28690% | 5.28690% | 5.28690% |
| 540 | +50% | 22.22699% | 22.27962% | 22.27962% | 22.27229% | 22.24088% |
| 540 | +100% | 28.27045% | 28.26308% | 28.26308% | 28.25575% | 28.16943% |
| 540 | 4× error | 0.72523% | 0.74794% | 0.74794% | 0.74794% | 0.74794% |
| 540 | 8× error | 15.56861% | 15.75802% | 15.75069% | 15.75069% | 15.75069% |
| 540 | W1 only +50% | 0.00736% | 0.00662% | 0.00662% | 0.00662% | 0.00662% |
| 540 | W2 only +50% | 0.09566% | 0.16364% | 0.16364% | 0.16364% | 0.16364% |
| 730 | +25% | 5.66370% | 5.73644% | 5.72876% | 5.72876% | 5.72876% |
| 730 | +50% | 23.86614% | 23.92127% | 23.92127% | 23.91359% | 23.88069% |
| 730 | +100% | 30.26204% | 30.25433% | 30.25433% | 30.24665% | 30.16437% |
| 730 | 4× error | 0.93843% | 0.96222% | 0.96222% | 0.96222% | 0.96222% |
| 730 | 8× error | 17.20727% | 17.40564% | 17.39796% | 17.39796% | 17.39796% |
| 730 | W1 only +50% | 0.00771% | 0.00693% | 0.00693% | 0.00693% | 0.00693% |
| 730 | W2 only +50% | 0.13271% | 0.20390% | 0.20390% | 0.20390% | 0.20390% |

The increases use the median flux or median reported error per band. Each eligible start contributes its exact interval length. The [injected choices](injected.csv) use zero-based visit indices and the same source keys and [calendar weights](../wise_history/first_visits.csv) as the original study. [Totals](settings.csv) use units of 2⁻³⁷ day. Endpoint conventions do not affect the continuous start distribution.
