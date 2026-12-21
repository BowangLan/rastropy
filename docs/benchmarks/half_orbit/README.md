# When should an eclipse search limit the width of a dip?

Among 15 known binaries, rejecting a wide dip **after fitting** left
**one** period match. Applying the same limit **during fitting** gave
**three**. The cost was seven extra candidates to inspect, including
five more misses. This comparison weights observations by their reported
errors and ranks fits by likelihood.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="After fitting versus during fitting, among 15 systems. With reported errors, likelihood matches rose from 1 to 3 and SNR stayed at 3. With equal weights they rose from 5 to 6 and stayed at 6. Review counts rose from 8 to 15, 13 to 14, 14 to 15 and 15 to 15.">
</picture>

[Save the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/half_orbit/compare.html)
and open it locally. Select **Gained** to see which fits changed.
Click a measurement to follow it across both plots. Switch to
**Later dates** to see whether the prediction held up.

[All outcomes](REPORT.md) · [Individual changes](changes.csv) ·
[Paired counts](transitions.csv) · [Plan](METHOD.md) ·
[Data and credit](../keller_sample/METHOD.md#data-credit)

## What changed?

[Keller et al. (2022), section 3.1](https://arxiv.org/pdf/2105.14028#page=3)
rejected light curves with winning eclipse widths greater than half
an orbit. Our alternative excludes those widths while searching. An
unusually wide maximum can otherwise hide a narrower peak at a different
period. Use the fitted width after rounding to phase bins. Keep a width
of exactly half a cycle.

**Astropy and Rastropy agreed under both policies.** The difference
comes from which durations the search considers. For the cost of
changing just the implementation, see the
[matched full-grid timings](../weighted_bls/README.md). This experiment
compares outcomes and does not estimate a speedup.

We searched 20,879 observations of all 33 known binaries, with two
weighting choices and two scores. The primary group includes the 15
systems in Table 1 whose published periods lie in the search range.
A match requires the **first** maximum within one frequency step of
the published value, at least five observations inside the fitted dip
and no period veto. Matching only at an equally high later peak is
counted separately. The earlier variability screen is shown separately
as well. Including it leaves one match under the original policy
and two under the alternative.

## Which two periods did we gain?

| System | Published period | Original winner | Limited winner | Distance in grid steps | Passed earlier screen |
|---|---:|---:|---:|---:|---|
| J2219+5628 | 0.08795522 d | 0.01127170 d | 0.08795517 d | 0.878 | Yes |
| J1724+6044 | 0.08872902 d | 0.01033778 d | 0.08872906 d | 0.605 | No |

The two new matches do not establish a general advantage. With
equal weights and depth signal-to-noise as the score, **six**
published periods matched under either policy. In this known sample
we can measure the review burden but cannot estimate how many
unrelated field stars would pass.

## Did the new fits predict later dips?

For each of the 33 systems and four settings, keep the fitted period,
width and center fixed. Compare the 45,673 separate measurements
from 2020–25 with [the original forecasts](../score_forecast/full.csv).
The [limited fits](limited.csv) gave 71 distinct windows across
132 predictions. None passed the [fixed phase test](../score_forecast/METHOD.md#phase-diagnostic)
under either policy. At the same cutoff of 1/2,640, the dates and
widths made success possible for only 31 of the new predictions,
down from 32. These later observations were already examined in the
earlier study, so this is an exploratory comparison.

- **J2219+5628** had 21 of 842 later measurements inside the predicted
  dip. Even ideal separation on these dates could only reach a
  phase fraction of 0.001374, above the cutoff of about 0.000379.
- **J1724+6044** had 27 of 2,108 inside. The cutoff was attainable,
  but the observed fraction was 0.002905. Its recovered discovery
  period alone would have given a misleading impression of certainty.

## Can I check the result?

The [five validation jobs](https://github.com/BowangLan/rastropy/actions/runs/50822192281)
preserved all **428,950,215 periods per setting**. At 258,559,513
periods the original duration list still applies. At the other
170,390,702 the jobs compared the shortened lists directly with
Astropy. For each setting we also tested a
[smaller set of possible winners](PROOF.md). With weighted likelihood
this required 1,882,556 trial refits. Both calculations produced the
same first index and tied peaks. Small calls can fall back to Astropy.
[Work counts](work.json) and [job hashes](known.json) separate those paths.

From a [source checkout](../../../README.md#install-with-uv), use
the following commands to rebuild the counts, verify masks against
Astropy and check the published charts. The second command also
rebuilds the grids and refits the recorded solutions. It needs the
measured commit in local Git history.

```sh
uv run --locked --no-sync python -m docs.benchmarks.half_orbit.tables --check
uv run --locked --no-sync python -m docs.benchmarks.half_orbit.verify known --git --grids --refit
```

To search a star with each solver, use the [example](../../../examples/short_eclipse_search.py)
and the same errors in both runs. Both searches can take minutes.

```sh
uv run --locked --no-sync python -m examples.short_eclipse_search J2219+5628 --errors
uv run --locked --no-sync python -m examples.short_eclipse_search J2219+5628 --errors --rust
```

[How to reproduce the full comparison](RUN.md) · [Direct checks and limitations](PROOF.md)
