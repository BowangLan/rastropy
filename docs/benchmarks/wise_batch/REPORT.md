# What did the solver and review changes each save?

[Design](METHOD.md) · [Jobs](records.json) · [Warm-ups and timed visits](visits.csv)

Divide the first time by the second inside each matched round. Report the median of those ratios, with a 95% bootstrap interval. Positive savings mean the second method took less time. Repeat columns compare each primary arm with its own repeat. Unstable repeats suppress the speedup and saving. Durations are medians, so stage times need not add to the displayed total.

Preparation includes FITS reading for observed hosts, or the calendar and injected light curves for the experiment. Finishing writes the CSV or counts all outcomes. Peak RSS includes startup and all work until the final timed step. Jobs use different machines and different inputs.

## [823 observed hosts](https://github.com/BowangLan/rastropy/actions/runs/50800825752/job/156774229310)

INTEL(R) XEON(R) PLATINUM 8573C · 24 rounds · [Journal](evidence/hosts/journal.jsonl)

| Method | Median peak MiB | Highest peak MiB |
|---|---:|---:|
| Astropy | 206.7 | 206.7 |
| Rastropy | 206.7 | 206.7 |
| Astropy + batch | 206.7 | 206.7 |
| Rastropy + batch | 206.7 | 206.7 |
| Astropy repeat | 206.7 | 206.7 |
| Rastropy repeat | 206.7 | 206.7 |
| Astropy + batch repeat | 206.7 | 206.7 |
| Rastropy + batch repeat | 206.7 | 206.7 |

### CPU time in seconds

| Change | First | Second | Ratio (95%) | Saved ms (95%) | First repeat (95%) | Second repeat (95%) | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| Switch solver · original review | 1.73913 | 0.36696 | 4.748 (4.707 to 4.773) | 1371.987 (1358.137 to 1381.045) | 0.999 to 1.010 | 0.999 to 1.005 | Faster |
| Switch solver · batched review | 1.66262 | 0.29204 | 5.697 (5.652 to 5.716) | 1369.650 (1353.709 to 1378.535) | 0.988 to 1.002 | 0.994 to 1.002 | Faster |
| Batch the review · Rastropy fits | 0.36696 | 0.29204 | 1.257 (1.252 to 1.262) | 75.003 (73.602 to 76.291) | 0.999 to 1.005 | 0.994 to 1.002 | Faster |
| Batch the review · Astropy fits | 1.73913 | 1.66262 | 1.048 (1.044 to 1.054) | 79.751 (73.056 to 88.037) | 0.999 to 1.010 | 0.988 to 1.002 | Inconclusive |
| Change both steps | 1.73913 | 0.29204 | 5.952 (5.910 to 5.993) | 1447.529 (1432.892 to 1455.154) | 0.999 to 1.010 | 0.994 to 1.002 | Faster |

| Stage | Astropy | Rastropy | Astropy + batch | Rastropy + batch |
|---|---:|---:|---:|---:|
| Entire job | 1.739126 | 0.366963 | 1.662620 | 0.292039 |
| Prepare | 0.231761 | 0.235592 | 0.231427 | 0.234644 |
| Fit | 1.393068 | 0.015367 | 1.389616 | 0.015233 |
| Review | 0.114196 | 0.114288 | 0.040941 | 0.040689 |
| Finish | 0.001436 | 0.001429 | 0.001367 | 0.001358 |

<details>
<summary>Stage comparisons and repeat intervals</summary>

| Change | Step | Ratio (95%) | First repeat | Second repeat | Decision |
|---|---|---:|---:|---:|---|
| Switch solver · original review | Prepare | 0.984 (0.978 to 0.987) | 0.995 to 1.002 | 0.997 to 1.008 | Inconclusive |
| Switch solver · original review | Fit | 90.518 (89.217 to 91.147) | 0.997 to 1.016 | 0.994 to 1.012 | Faster |
| Switch solver · original review | Review | 0.998 (0.993 to 1.005) | 0.993 to 1.009 | 0.994 to 1.003 | Inconclusive |
| Switch solver · original review | Finish | 1.008 (0.995 to 1.016) | 0.992 to 1.007 | 0.984 to 1.002 | Inconclusive |
| Switch solver · batched review | Prepare | 0.986 (0.983 to 0.990) | 0.993 to 1.003 | 0.993 to 1.001 | Inconclusive |
| Switch solver · batched review | Fit | 90.756 (90.136 to 91.913) | 0.987 to 1.004 | 0.994 to 1.006 | Faster |
| Switch solver · batched review | Review | 1.008 (1.003 to 1.011) | 0.997 to 1.003 | 0.995 to 1.013 | Inconclusive |
| Switch solver · batched review | Finish | 1.005 (0.995 to 1.015) | 0.990 to 1.005 | 0.987 to 1.005 | Inconclusive |
| Batch the review · Rastropy fits | Prepare | 1.004 (1.000 to 1.010) | 0.997 to 1.008 | 0.993 to 1.001 | Inconclusive |
| Batch the review · Rastropy fits | Fit | 1.005 (0.999 to 1.013) | 0.994 to 1.012 | 0.994 to 1.006 | Inconclusive |
| Batch the review · Rastropy fits | Review | 2.821 (2.804 to 2.836) | 0.994 to 1.003 | 0.995 to 1.013 | Faster |
| Batch the review · Rastropy fits | Finish | 1.057 (1.040 to 1.064) | 0.984 to 1.002 | 0.987 to 1.005 | Faster |
| Batch the review · Astropy fits | Prepare | 1.000 (0.995 to 1.005) | 0.995 to 1.002 | 0.993 to 1.003 | Inconclusive |
| Batch the review · Astropy fits | Fit | 1.002 (1.000 to 1.016) | 0.997 to 1.016 | 0.987 to 1.004 | Inconclusive |
| Batch the review · Astropy fits | Review | 2.788 (2.773 to 2.805) | 0.993 to 1.009 | 0.997 to 1.003 | Faster |
| Batch the review · Astropy fits | Finish | 1.053 (1.045 to 1.062) | 0.992 to 1.007 | 0.990 to 1.005 | Faster |
| Change both steps | Prepare | 0.986 (0.982 to 0.989) | 0.995 to 1.002 | 0.993 to 1.001 | Inconclusive |
| Change both steps | Fit | 91.344 (90.518 to 91.998) | 0.997 to 1.016 | 0.994 to 1.006 | Faster |
| Change both steps | Review | 2.815 (2.798 to 2.832) | 0.993 to 1.009 | 0.995 to 1.013 | Faster |
| Change both steps | Finish | 1.061 (1.050 to 1.067) | 0.992 to 1.007 | 0.987 to 1.005 | Faster |

</details>

### Elapsed time in seconds

| Change | First | Second | Ratio (95%) | Saved ms (95%) | First repeat (95%) | Second repeat (95%) | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| Switch solver · original review | 1.73928 | 0.36699 | 4.748 (4.707 to 4.773) | 1372.105 (1357.872 to 1381.122) | 0.999 to 1.010 | 0.999 to 1.005 | Faster |
| Switch solver · batched review | 1.66269 | 0.29205 | 5.697 (5.651 to 5.716) | 1369.701 (1353.805 to 1378.624) | 0.988 to 1.002 | 0.994 to 1.002 | Faster |
| Batch the review · Rastropy fits | 0.36699 | 0.29205 | 1.257 (1.252 to 1.262) | 75.027 (73.617 to 76.267) | 0.999 to 1.005 | 0.994 to 1.002 | Faster |
| Batch the review · Astropy fits | 1.73928 | 1.66269 | 1.048 (1.044 to 1.054) | 79.747 (73.068 to 88.053) | 0.999 to 1.010 | 0.988 to 1.002 | Inconclusive |
| Change both steps | 1.73928 | 0.29205 | 5.952 (5.910 to 5.993) | 1447.659 (1433.011 to 1455.285) | 0.999 to 1.010 | 0.994 to 1.002 | Faster |

| Stage | Astropy | Rastropy | Astropy + batch | Rastropy + batch |
|---|---:|---:|---:|---:|
| Entire job | 1.739277 | 0.366989 | 1.662692 | 0.292054 |
| Prepare | 0.231773 | 0.235609 | 0.231447 | 0.234642 |
| Fit | 1.393142 | 0.015366 | 1.389686 | 0.015240 |
| Review | 0.114212 | 0.114426 | 0.040940 | 0.040696 |
| Finish | 0.001435 | 0.001428 | 0.001366 | 0.001358 |

<details>
<summary>Stage comparisons and repeat intervals</summary>

| Change | Step | Ratio (95%) | First repeat | Second repeat | Decision |
|---|---|---:|---:|---:|---|
| Switch solver · original review | Prepare | 0.984 (0.978 to 0.987) | 0.995 to 1.002 | 0.997 to 1.009 | Inconclusive |
| Switch solver · original review | Fit | 90.533 (89.229 to 91.126) | 0.997 to 1.016 | 0.995 to 1.012 | Faster |
| Switch solver · original review | Review | 0.996 (0.993 to 1.005) | 0.993 to 1.009 | 0.994 to 1.006 | Inconclusive |
| Switch solver · original review | Finish | 1.008 (0.994 to 1.016) | 0.992 to 1.005 | 0.984 to 1.002 | Inconclusive |
| Switch solver · batched review | Prepare | 0.986 (0.983 to 0.989) | 0.993 to 1.003 | 0.993 to 1.001 | Inconclusive |
| Switch solver · batched review | Fit | 90.719 (90.147 to 91.923) | 0.987 to 1.004 | 0.994 to 1.006 | Faster |
| Switch solver · batched review | Review | 1.009 (1.003 to 1.011) | 0.997 to 1.003 | 0.995 to 1.013 | Inconclusive |
| Switch solver · batched review | Finish | 1.005 (0.995 to 1.014) | 0.990 to 1.006 | 0.987 to 1.005 | Inconclusive |
| Batch the review · Rastropy fits | Prepare | 1.004 (1.000 to 1.010) | 0.997 to 1.009 | 0.993 to 1.001 | Inconclusive |
| Batch the review · Rastropy fits | Fit | 1.004 (0.999 to 1.013) | 0.995 to 1.012 | 0.994 to 1.006 | Inconclusive |
| Batch the review · Rastropy fits | Review | 2.821 (2.804 to 2.836) | 0.994 to 1.006 | 0.995 to 1.013 | Faster |
| Batch the review · Rastropy fits | Finish | 1.057 (1.040 to 1.064) | 0.984 to 1.002 | 0.987 to 1.005 | Faster |
| Batch the review · Astropy fits | Prepare | 1.000 (0.995 to 1.005) | 0.995 to 1.002 | 0.993 to 1.003 | Inconclusive |
| Batch the review · Astropy fits | Fit | 1.002 (1.000 to 1.016) | 0.997 to 1.016 | 0.987 to 1.004 | Inconclusive |
| Batch the review · Astropy fits | Review | 2.788 (2.773 to 2.805) | 0.993 to 1.009 | 0.997 to 1.003 | Faster |
| Batch the review · Astropy fits | Finish | 1.053 (1.045 to 1.063) | 0.992 to 1.005 | 0.990 to 1.006 | Faster |
| Change both steps | Prepare | 0.986 (0.982 to 0.989) | 0.995 to 1.002 | 0.993 to 1.001 | Inconclusive |
| Change both steps | Fit | 91.355 (90.530 to 92.009) | 0.997 to 1.016 | 0.994 to 1.006 | Faster |
| Change both steps | Review | 2.815 (2.798 to 2.832) | 0.993 to 1.009 | 0.995 to 1.013 | Faster |
| Change both steps | Finish | 1.063 (1.050 to 1.065) | 0.992 to 1.005 | 0.987 to 1.005 | Faster |

</details>

## [Single-visit experiment](https://github.com/BowangLan/rastropy/actions/runs/50800825752/job/156774228860)

AMD EPYC 9V74 80-Core Processor · 8 rounds · [Journal](evidence/injections/journal.jsonl)

| Method | Median peak MiB | Highest peak MiB |
|---|---:|---:|
| Astropy | 153.8 | 154.0 |
| Rastropy | 159.2 | 159.3 |
| Astropy + batch | 156.7 | 156.9 |
| Rastropy + batch | 162.1 | 162.5 |
| Astropy repeat | 153.8 | 154.0 |
| Rastropy repeat | 159.3 | 159.4 |
| Astropy + batch repeat | 156.7 | 156.8 |
| Rastropy + batch repeat | 162.3 | 162.5 |

### CPU time in seconds

| Change | First | Second | Ratio (95%) | Saved ms (95%) | First repeat (95%) | Second repeat (95%) | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| Switch solver · original review | 50.47367 | 3.34065 | 15.078 (14.890 to 15.195) | 47114.655 (46703.449 to 47386.816) | 0.988 to 0.997 | 1.000 to 1.015 | Faster |
| Switch solver · batched review | 48.86037 | 1.36415 | 35.709 (35.380 to 35.990) | 47502.338 (47064.271 to 47731.581) | 0.986 to 1.017 | 0.994 to 1.001 | Faster |
| Batch the review · Rastropy fits | 3.34065 | 1.36415 | 2.441 (2.420 to 2.471) | 1968.608 (1950.658 to 1998.897) | 1.000 to 1.015 | 0.994 to 1.001 | Faster |
| Batch the review · Astropy fits | 50.47367 | 48.86037 | 1.035 (1.016 to 1.046) | 1715.623 (764.608 to 2249.707) | 0.988 to 0.997 | 0.986 to 1.017 | Inconclusive |
| Change both steps | 50.47367 | 1.36415 | 36.957 (36.461 to 37.229) | 49090.793 (48653.974 to 49387.682) | 0.988 to 0.997 | 0.994 to 1.001 | Faster |

| Stage | Astropy | Rastropy | Astropy + batch | Rastropy + batch |
|---|---:|---:|---:|---:|
| Entire job | 50.473668 | 3.340650 | 48.860366 | 1.364146 |
| Prepare | 0.051748 | 0.049171 | 0.051831 | 0.049043 |
| Fit | 47.567558 | 0.437543 | 47.928395 | 0.437839 |
| Review | 2.799950 | 2.815067 | 0.846461 | 0.845771 |
| Finish | 0.033642 | 0.034358 | 0.032070 | 0.032181 |

<details>
<summary>Stage comparisons and repeat intervals</summary>

| Change | Step | Ratio (95%) | First repeat | Second repeat | Decision |
|---|---|---:|---:|---:|---|
| Switch solver · original review | Prepare | 1.056 (1.039 to 1.072) | 0.990 to 1.023 | 0.972 to 1.009 | Faster |
| Switch solver · original review | Fit | 108.779 (106.426 to 109.146) | 0.988 to 0.997 | 0.983 to 1.020 | Faster |
| Switch solver · original review | Review | 1.000 (0.989 to 1.005) | 0.993 to 1.009 | 0.998 to 1.021 | Inconclusive |
| Switch solver · original review | Finish | 0.985 (0.975 to 1.004) | 0.989 to 1.020 | 0.992 to 1.033 | Inconclusive |
| Switch solver · batched review | Prepare | 1.056 (1.054 to 1.060) | 0.981 to 1.028 | 0.982 to 1.009 | Faster |
| Switch solver · batched review | Fit | 109.419 (108.136 to 110.359) | 0.986 to 1.017 | 0.966 to 1.005 | Faster |
| Switch solver · batched review | Review | 0.999 (0.985 to 1.013) | 0.996 to 1.015 | 0.997 to 1.018 | Inconclusive |
| Switch solver · batched review | Finish | 0.997 (0.972 to 1.004) | 0.988 to 1.011 | 0.972 to 1.014 | Inconclusive |
| Batch the review · Rastropy fits | Prepare | 1.004 (0.979 to 1.023) | 0.972 to 1.009 | 0.982 to 1.009 | Inconclusive |
| Batch the review · Rastropy fits | Fit | 1.001 (0.989 to 1.016) | 0.983 to 1.020 | 0.966 to 1.005 | Inconclusive |
| Batch the review · Rastropy fits | Review | 3.320 (3.259 to 3.375) | 0.998 to 1.021 | 0.997 to 1.018 | Faster |
| Batch the review · Rastropy fits | Finish | 1.064 (1.038 to 1.095) | 0.992 to 1.033 | 0.972 to 1.014 | Faster |
| Batch the review · Astropy fits | Prepare | 0.994 (0.988 to 1.020) | 0.990 to 1.023 | 0.981 to 1.028 | Inconclusive |
| Batch the review · Astropy fits | Fit | 0.995 (0.976 to 1.006) | 0.988 to 0.997 | 0.986 to 1.017 | Inconclusive |
| Batch the review · Astropy fits | Review | 3.317 (3.293 to 3.361) | 0.993 to 1.009 | 0.996 to 1.015 | Faster |
| Batch the review · Astropy fits | Finish | 1.050 (1.038 to 1.072) | 0.989 to 1.020 | 0.988 to 1.011 | Faster |
| Change both steps | Prepare | 1.053 (1.043 to 1.073) | 0.990 to 1.023 | 0.982 to 1.009 | Faster |
| Change both steps | Fit | 108.231 (107.548 to 110.131) | 0.988 to 0.997 | 0.966 to 1.005 | Faster |
| Change both steps | Review | 3.315 (3.276 to 3.340) | 0.993 to 1.009 | 0.997 to 1.018 | Faster |
| Change both steps | Finish | 1.042 (1.037 to 1.054) | 0.989 to 1.020 | 0.972 to 1.014 | Inconclusive |

</details>

### Elapsed time in seconds

| Change | First | Second | Ratio (95%) | Saved ms (95%) | First repeat (95%) | Second repeat (95%) | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| Switch solver · original review | 50.47769 | 3.34202 | 15.079 (14.890 to 15.185) | 47118.465 (46706.225 to 47389.077) | 0.988 to 0.997 | 1.000 to 1.015 | Faster |
| Switch solver · batched review | 48.86467 | 1.36426 | 35.709 (35.381 to 35.991) | 47506.560 (47068.628 to 47735.376) | 0.986 to 1.017 | 0.994 to 1.001 | Faster |
| Batch the review · Rastropy fits | 3.34202 | 1.36426 | 2.442 (2.420 to 2.471) | 1969.889 (1950.765 to 1999.036) | 1.000 to 1.015 | 0.994 to 1.001 | Faster |
| Batch the review · Astropy fits | 50.47769 | 48.86467 | 1.035 (1.016 to 1.046) | 1715.639 (764.766 to 2251.609) | 0.988 to 0.997 | 0.986 to 1.017 | Inconclusive |
| Change both steps | 50.47769 | 1.36426 | 36.958 (36.461 to 37.229) | 49094.720 (48656.825 to 49390.642) | 0.988 to 0.997 | 0.994 to 1.001 | Faster |

| Stage | Astropy | Rastropy | Astropy + batch | Rastropy + batch |
|---|---:|---:|---:|---:|
| Entire job | 50.477685 | 3.342015 | 48.864666 | 1.364261 |
| Prepare | 0.051756 | 0.049171 | 0.051831 | 0.049053 |
| Fit | 47.571412 | 0.437557 | 47.932644 | 0.437853 |
| Review | 2.800099 | 2.815222 | 0.846503 | 0.845829 |
| Finish | 0.033652 | 0.034366 | 0.032075 | 0.032181 |

<details>
<summary>Stage comparisons and repeat intervals</summary>

| Change | Step | Ratio (95%) | First repeat | Second repeat | Decision |
|---|---|---:|---:|---:|---|
| Switch solver · original review | Prepare | 1.056 (1.039 to 1.072) | 0.989 to 1.024 | 0.972 to 1.008 | Faster |
| Switch solver · original review | Fit | 108.782 (106.426 to 109.143) | 0.988 to 0.997 | 0.983 to 1.020 | Faster |
| Switch solver · original review | Review | 1.000 (0.989 to 1.005) | 0.993 to 1.009 | 0.998 to 1.021 | Inconclusive |
| Switch solver · original review | Finish | 0.985 (0.975 to 1.004) | 0.989 to 1.020 | 0.992 to 1.033 | Inconclusive |
| Switch solver · batched review | Prepare | 1.056 (1.054 to 1.059) | 0.981 to 1.028 | 0.982 to 1.009 | Faster |
| Switch solver · batched review | Fit | 109.420 (108.142 to 110.354) | 0.986 to 1.017 | 0.966 to 1.005 | Faster |
| Switch solver · batched review | Review | 0.999 (0.985 to 1.013) | 0.996 to 1.015 | 0.998 to 1.018 | Inconclusive |
| Switch solver · batched review | Finish | 0.997 (0.971 to 1.004) | 0.988 to 1.011 | 0.972 to 1.014 | Inconclusive |
| Batch the review · Rastropy fits | Prepare | 1.003 (0.979 to 1.023) | 0.972 to 1.008 | 0.982 to 1.009 | Inconclusive |
| Batch the review · Rastropy fits | Fit | 1.001 (0.989 to 1.016) | 0.983 to 1.020 | 0.966 to 1.005 | Inconclusive |
| Batch the review · Rastropy fits | Review | 3.320 (3.259 to 3.375) | 0.998 to 1.021 | 0.998 to 1.018 | Faster |
| Batch the review · Rastropy fits | Finish | 1.064 (1.038 to 1.095) | 0.992 to 1.033 | 0.972 to 1.014 | Faster |
| Batch the review · Astropy fits | Prepare | 0.994 (0.988 to 1.020) | 0.989 to 1.024 | 0.981 to 1.028 | Inconclusive |
| Batch the review · Astropy fits | Fit | 0.995 (0.976 to 1.006) | 0.988 to 0.997 | 0.986 to 1.017 | Inconclusive |
| Batch the review · Astropy fits | Review | 3.317 (3.293 to 3.361) | 0.993 to 1.009 | 0.996 to 1.015 | Faster |
| Batch the review · Astropy fits | Finish | 1.051 (1.038 to 1.072) | 0.989 to 1.020 | 0.988 to 1.011 | Faster |
| Change both steps | Prepare | 1.052 (1.042 to 1.073) | 0.989 to 1.024 | 0.982 to 1.009 | Faster |
| Change both steps | Fit | 108.233 (107.551 to 110.135) | 0.988 to 0.997 | 0.966 to 1.005 | Faster |
| Change both steps | Review | 3.315 (3.276 to 3.340) | 0.993 to 1.009 | 0.998 to 1.018 | Faster |
| Change both steps | Finish | 1.042 (1.037 to 1.054) | 0.989 to 1.020 | 0.972 to 1.014 | Inconclusive |

</details>

## Replay of the 276 observed candidates

On one CPU, the four timed programs had identical answers. We also applied [three stored magnitude conversions](../wise_platform/README.md) to the same exposures. For each set of inputs the two review methods and both solvers matched each other. Every parent ID, date, visit count, cut and category in the output CSV agreed across all three conversions. The numbers below count scores that differed from [the stored file](evidence/hosts/hosts.csv).

| Conversion | Changed run scores of 238 | Changed review scores of 38 | Largest relative change | CSV digest prefix |
|---|---:|---:|---:|---|
| x86-3.11, x86-3.12 | 0 | 0 | 0 | `f2181b81671b2675` |
| x86-3.11-limited, x86-3.12-limited, arm-3.12 | 77 | 18 | 5.69e-15 | `3ab39c8f2f41c871` |
| apple-3.12 | 77 | 18 | 5.69e-15 | `8c020813bca47542` |

Relative changes use the absolute difference divided by the absolute score from the timed file. This replay holds fluxes fixed for each comparison. The conversion labels refer to previously collected inputs. We only timed the two named Linux jobs. [Full fingerprints](replayed.json) · [Replay code](replay.py)
