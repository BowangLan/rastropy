# Which WISE alerts repeat after splitting exposures?

[Design](METHOD.md) · [Source records](hosts.csv) · [All 544 host comparisons](outcomes.csv)
· [Counts by sample](cohorts.csv) · [Counts by split](splits.csv)

## Original follow-up targets

We looked at **16 hosts** flagged for
[single-visit review](../infrared_alerts/README.md). Keep a visit if
it has at least six accepted exposures. This keeps
**8,342 of 10,723 visits**
and 109,672 exposures. The review targets themselves
account for 326 of these exposures.

* **16 of 16** targets were available
  on both sides. None was lost for lack of a comparison visit.
* Repeating the search on **all** exposures from the retained visits
  preserved **12** original review locations.
  Removing other visits therefore changed the outcome for
  **4** of these targets.
* The primary alternating split repeated **5/16**
  alerts, or **5/16** of those available.
  Among the 15 earlier date matches the count was
  **5**. For the earlier/later split, these counts were
  **6** and **6**.
* With random assignment the median number repeating in both
  halves was **6**, ranging from **4
  to 9** across 32 splits. Among earlier date matches
  the median was 6
  (4–9).
  Four repeated in every random split. Three repeated in none.

![Host by host recovery across exposure splits](matrix.svg)

“Visit” uses one-based numbering in this table and the interactive
display. The [CSV files](hosts.csv) use zero-based indices. Counts
before and after requiring six exposures are per host. “Full” uses
all exposures on that restricted set. A and B refer to alternating
exposures. For a random split, “Selected” requires both halves to
pick that visit for review. “Bright” requires only that **both bands**
are high there in **both halves**, before ranking or giving priority
to runs of two or more visits.

| Host | Visit | Exposures | Visits | Full | A | B | Selected | Bright |
|---|---:|---:|---:|---|---|---|---:|---:|
| J125628.49-071845.5 | 5 | 24 | 21 → 20 | Same visit | Same visit | Same visit | 32/32 | 32/32 |
| J193357.32+654016.8 | 6 | 52 | 19 → 19 | Same visit | Same visit | Same visit | 32/32 | 32/32 |
| J022215.45+373115.5 | 6 | 10 | 18 → 17 | Same visit | Same visit | Same visit | 32/32 | 32/32 |
| J163641.60+092458.9 | 9 | 15 | 15 → 12 | Same visit | Same visit | Same visit | 32/32 | 32/32 |
| J043128.08-040627.2 | 8 | 14 | 20 → 20 | Same visit | Same visit | Same visit | 30/32 | 31/32 |
| J195455.75+522045.6 | 16 | 20 | 20 → 20 | Same visit | No alert | Same visit | 11/32 | 19/32 |
| J182418.47+634352.8 | 6 | 66 | 18 → 16 | Same visit | Same visit | No alert | 7/32 | 7/32 |
| J141537.79+374406.4 | 14 | 18 | 21 → 21 | Same visit | Same visit | No alert | 6/32 | 10/32 |
| J235410.21+162837.0 | 17 | 11 | 21 → 21 | Same visit | No alert | Same visit | 6/32 | 9/32 |
| J141548.80+090354.8 | 8 | 12 | 17 → 13 | Same visit | Other visit | Same visit | 6/32 | 27/32 |
| J021443.11+102533.3 | 11 | 7 | 17 → 12 | No alert | Same visit | No alert | 3/32 | 3/32 |
| J081438.96-023324.0 | 2 | 11 | 6 → 6 | Same visit | Same visit | No alert | 3/32 | 4/32 |
| J165020.08+190240.3 | 12 | 15 | 20 → 20 | Same visit | No alert | No alert | 1/32 | 1/32 |
| J040118.89+721933.0 | 3 | 15 | 4 → 2 | No alert | No alert | No alert | 0/32 | 0/32 |
| J131854.38+611152.9 | 13 | 21 | 19 → 10 | No alert | No alert | Same visit | 0/32 | 0/32 |
| J134011.15+422933.8 | 7 | 15 | 21 → 14 | No alert | No alert | No alert | 0/32 | 0/32 |

In the alternating split **6** targets were bright on both
sides. In the earlier/later split the count was **7**.
The median was 7 in the random splits
(range 5–11).
For **J141548.80+090354.8** the target was bright on both sides
27 times but was selected only 6 times.
This alert had also missed the original 90-day reference window.
Looking at only the selected visit can hide competition from other
bright visits on the same light curve.

## All 582 hosts and 582 nearby field sources

A host can change category as the available measurements change.
The all-exposure search on retained visits issued 15
host reviews, including 12 at their original
location. It issued 0 field reviews. The earlier/later
split had 7 agreeing host pairs, including 1
at a new location. The table includes every source, even without
enough data for a fit on either side.

| Sample | Split | Fitted | Either | Both | Same | New | Replaced run |
|---|---|---:|---:|---:|---:|---:|---:|
| Host | Alternating | 539 | 20 | 6 | 5 | 0 | 0 |
| Host | Earlier/later | 539 | 24 | 8 | 7 | 1 | 0 |
| Host | Random | 539 | 19 (16–25) | 7.5 (4–10) | 7 (4–9) | 0 (0–3) | 0 (0–1) |
| Field | Alternating | 216 | 0 | 0 | 0 | 0 | 0 |
| Field | Earlier/later | 216 | 0 | 0 | 0 | 0 | 0 |
| Field | Random | 216 | 0 | 0 | 0 | 0 | 0 |

“Fitted” counts sources with at least two retained visits on each
side. “Either” and “Both” count sources with a single-visit review.
“Same” requires identical original visit IDs. “New” counts agreeing
reviews where the original **unrestricted** search did not review
that visit. “Replaced run” is the subset where an original two-visit
candidate became a review. [The complete counts](cohorts.csv)
also compare against the restricted search.

Random entries give medians and ranges. Of 32 random splits, 15
produced a new agreeing review on at least one host and 9
included one that replaced an original run. Halving the number of
measurements can change dates, fluxes, uncertainties, blocks and
baseline estimates. None of these changes tests whether a source is
a genuine flare. Only 216 of the nearby field objects
could be fitted on both sides.

## What was verified?

We recomputed the unsplit visits with the [saved conversion](power.json).
Relative to the earlier paired experiment, 44
of 132 scores differed. Identities, candidate types, visit counts
and chosen dates matched.

The archived [Astropy](evidence/stock.json) and [Rust](evidence/rust.json)
records agree across 70 stages. They contain
**105,876 Bayesian Blocks fits** and
**569,696 returned boundary values**. This is an untimed
comparison. The dispatch check found no fallbacks. [Inspect the
verification rules and limits](README.md#what-can-this-prove).
