# How many additional candidates match a known period?

Every comparison keeps the implementation, weights and objective fixed. The left count rejects a wide winner after fitting. The right count limits the fitted width during fitting, then tests the winning period and the number of observations as before. A gain or loss always refers to the named outcome. Gaining a veto means rejecting an additional source.

[Summary](README.md) · [Individual outcomes](changes.csv) · [All transitions](transitions.csv) · [Original forecasts](../score_forecast/full.csv) · [Limited forecasts](limited.csv)

## Validation work

The first three columns of counts cover every period once per setting. Every period starting with the full duration list has the original solution available. Only groups where a duration disappears need another direct comparison. The last two counts describe a second, independently checked way to recover the first maximum.

| Setting | All periods | Full list retained | Shorter list | Old box too wide | Competitive refits |
|---|---:|---:|---:|---:|---:|
| Weighted likelihood | 428,950,215 | 258,559,513 | 170,390,702 | 64,680,886 | 1,882,556 |
| Weighted SNR | 428,950,215 | 258,559,513 | 170,390,702 | 22,324,218 | 274,429 |
| Equal likelihood | 428,950,215 | 258,559,513 | 170,390,702 | 43,203,644 | 9,793 |
| Equal SNR | 428,950,215 | 258,559,513 | 170,390,702 | 4,842,648 | 78 |

All 264 bands gave the same winning indices and equal maxima in both calculations. A period only needs a competitive refit if its original winner was too wide and the original power can still meet or beat the best surviving power. [Assumptions and tie handling](PROOF.md) · [All counts by setting](work.json)

## 15 in-range binaries from Table 1

Each row counts systems. A direct match uses the first winning period within one frequency step of the reference. The equal-maximum row checks **any** tied peak, including the first. The earlier variability screen applies only to the row labeled all cuts. The primary result uses weighted likelihood and the post-search cuts.

### Weighted likelihood

| Outcome | After fit | During fit | Kept | Gained | Lost | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Direct before cuts | 1 | 3 | 1 | 2 | 0 | 12 |
| **Direct after post-search cuts** | 1 | 3 | 1 | 2 | 0 | 12 |
| Direct after all cuts | 1 | 2 | 1 | 1 | 0 | 13 |
| Candidates for review | 8 | 15 | 8 | 7 | 0 | 0 |
| Several equal maxima | 2 | 3 | 2 | 1 | 0 | 12 |
| Any direct among equal maxima | 3 | 6 | 3 | 3 | 0 | 9 |
| Harmonic before cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Harmonic after post-search cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Too wide | 7 | 0 | 0 | 0 | 7 | 8 |
| Period veto | 0 | 0 | 0 | 0 | 0 | 15 |
| Too few observations | 0 | 0 | 0 | 0 | 0 | 15 |

### Weighted SNR

| Outcome | After fit | During fit | Kept | Gained | Lost | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Direct before cuts | 3 | 3 | 3 | 0 | 0 | 12 |
| **Direct after post-search cuts** | 3 | 3 | 3 | 0 | 0 | 12 |
| Direct after all cuts | 2 | 2 | 2 | 0 | 0 | 13 |
| Candidates for review | 13 | 14 | 13 | 1 | 0 | 1 |
| Several equal maxima | 3 | 3 | 3 | 0 | 0 | 12 |
| Any direct among equal maxima | 6 | 6 | 6 | 0 | 0 | 9 |
| Harmonic before cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Harmonic after post-search cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Too wide | 2 | 0 | 0 | 0 | 2 | 13 |
| Period veto | 0 | 1 | 0 | 1 | 0 | 14 |
| Too few observations | 0 | 0 | 0 | 0 | 0 | 15 |

### Equal likelihood

| Outcome | After fit | During fit | Kept | Gained | Lost | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Direct before cuts | 5 | 6 | 5 | 1 | 0 | 9 |
| **Direct after post-search cuts** | 5 | 6 | 5 | 1 | 0 | 9 |
| Direct after all cuts | 4 | 4 | 4 | 0 | 0 | 11 |
| Candidates for review | 14 | 15 | 14 | 1 | 0 | 0 |
| Several equal maxima | 7 | 7 | 7 | 0 | 0 | 8 |
| Any direct among equal maxima | 9 | 10 | 9 | 1 | 0 | 5 |
| Harmonic before cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Harmonic after post-search cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Too wide | 1 | 0 | 0 | 0 | 1 | 14 |
| Period veto | 0 | 0 | 0 | 0 | 0 | 15 |
| Too few observations | 0 | 0 | 0 | 0 | 0 | 15 |

### Equal SNR

| Outcome | After fit | During fit | Kept | Gained | Lost | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Direct before cuts | 6 | 6 | 6 | 0 | 0 | 9 |
| **Direct after post-search cuts** | 6 | 6 | 6 | 0 | 0 | 9 |
| Direct after all cuts | 4 | 4 | 4 | 0 | 0 | 11 |
| Candidates for review | 15 | 15 | 15 | 0 | 0 | 0 |
| Several equal maxima | 7 | 7 | 7 | 0 | 0 | 8 |
| Any direct among equal maxima | 10 | 10 | 10 | 0 | 0 | 5 |
| Harmonic before cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Harmonic after post-search cuts | 0 | 0 | 0 | 0 | 0 | 15 |
| Too wide | 0 | 0 | 0 | 0 | 0 | 15 |
| Period veto | 0 | 0 | 0 | 0 | 0 | 15 |
| Too few observations | 0 | 0 | 0 | 0 | 0 | 15 |

## All 33 systems

Several vetoes can apply to one source. Forecast counts use all systems regardless of the cuts. Possible means that the later observing dates could permit the fixed test to pass with ideal data. The threshold is 1/2,640 for each prediction.

| Setting | Changed periods | Changed discovery masks | Review | Possible | Later test passed |
|---|---:|---:|---:|---:|---:|
| Weighted likelihood | 14 | 15 | 17 → 32 | 7 → 8 | 0 → 0 |
| Weighted SNR | 5 | 5 | 27 → 31 | 10 → 8 | 0 → 0 |
| Equal likelihood | 7 | 7 | 25 → 31 | 8 → 8 | 0 → 0 |
| Equal SNR | 1 | 2 | 31 → 33 | 7 → 7 | 0 → 0 |

The [paired counts](transitions.csv) also separate every published table. Cohorts overlap. The 132 predictions per policy share data and some windows are identical. The later measurements were already used to evaluate the earlier predictions when this experiment was designed.
