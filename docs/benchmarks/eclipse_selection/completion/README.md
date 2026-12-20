# Completing interrupted searches without replacing any measured pair

This is an **amendment** to the [frozen experiment](../METHOD.md).
The original native-only comparison failed for at least one search.
We retain that failure. The additional analysis asks what the public
Rastropy scope does on the entire sample, **including delegation**.
It cannot turn a fallback into evidence for the Rust kernel.

## Why the original job stopped

[Group 4](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694304)
completed the six scenarios for each of indices 16, 17 and 18, then
stopped at the Rust route assertion for the unaltered curve of Gaia
DR2 1187117793700269952 (index 19). The journal contains a header and
36 successful visits. Its SHA-256 is
`32186140ab8c601e15acaa0299363c012ee4b7f36b13e140b6ed9072baa023e5`.
We recovered it from the original hosted artifact, ID 17389656461
with ZIP digest `4feefd529bc825ba8467b55346045ff38bcef0178c774d3c3b4c64eebbf3096b`.

On the original discovery measurements a local diagnostic bisected
declined Rust blocks of the short-period grid until it isolated 17
individual declines. It stopped early, so this is **not** a count for
the full grid. The first case was trial 74,892 (zero based), with
period 0.009442419428207281 days. Astropy returned negative infinite
power on all 17. It returned finite power on each following period.
The long grid did not decline locally. These checks did not use the
later validation observations.

The [Astropy 7.2.4 kernel](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c#L178-L220)
sets power to negative infinity before searching. It must find an
eligible window with a nonnegative fitted depth to replace that
value. A trial with no such window has no defined depth, error,
duration, center, signal-to-noise ratio or log likelihood. The
[wrapper](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/_impl.pyx#L61-L67)
allocates uninitialized storage. Even two stock runs need not agree
on the contents of these six slots. The original protocol's raw
comparison is therefore undefined in this case. The
[public scope](../../../transit-search.md#trials-without-a-valid-fit)
delegates the entire affected band to Astropy.

## Rules for completing the sample

* Preserve every fully matched pair from the original job. Read its
  journal from the first line, in the registered order, and compare
  its digests against the hosted log. Preserve a final unpaired visit
  if present, but exclude it from all paired statistics. Include the
  original job failure and any lost or incomplete records in reporting.
* Rebuild the **original** library and locked dependencies from
  [057cbbb](https://github.com/BowangLan/rastropy/tree/057cbbbfa929a635291c3f5e36ee74b3af823906).
  The supplementary worker lives in this directory. Check that the
  discovery measurements, scenario code, grid construction, scoring
  and validation checks are unchanged. Retain the original ordering,
  full inputs, all periods, both bands, durations, first-peak rule,
  ties, cut decisions and separate later phase test. Do not filter
  a source based on fit success.
* Complete only the missing pairs. Record the original and additional
  visits separately, with distinct code, machine and build identities.
  Do not pool a lone visit from one host with a visit from another.
  If another original group stops, use the same rules for its missing
  suffix. A new group or target requires its own journal. Do not pick
  the fastest run or keep retrying a disagreement.
* Compare all periods and **all powers**. Require at least one finite,
  positive winning peak and reject any nonfinite power other than
  negative infinity. Save every no-fit index. Require complete output
  layout, ownership and independence. For hashing only, replace the
  six undefined slots at these indices with negative infinity in
  separate copies. Keep every defined byte unchanged. Neither the
  search nor the public result is modified. A finite trial still needs
  exact agreement in all eight arrays. A change in the set of failed
  trials changes both the power hash and the index list.
* Accept **only** a single restored Rust call on an all-finite band
  or a single restored fallback on a band with a confirmed no-fit
  trial. Reject all other dispatch, warning, binding and state changes.
  Check the no-fit indices again with stock Astropy independently
  of the two complete searches. Do not use the six unspecified values
  for scientific interpretation or publish uninitialized bytes.
* Supplementary comparisons include the cost of delegation in full.
  Show how many bands and trials went to each route. Report the
  original native-only coverage separately. Continue to treat single
  visits as feasibility measurements without stable speedup claims.

## When a million periods have identical likelihood

The [first supplementary job](https://github.com/BowangLan/rastropy/actions/runs/50686096607/job/156402433995)
stopped in the original output recorder after timing. Its
[journal](attempt-446b377.jsonl) contains **no completed visits**.
The file came from artifact 17390750912 with ZIP SHA-256
`f980125434c01da70255fe1cf8d5429e344a8fbb21b232c96b36bead1232ba35`.
The [original recorder](../../eclipse_grid/worker.py) rejected more
than 10,000 equally powerful periods. A diagnostic on the long grid
of index 19 returned **1,482,120** equal maxima for 177 observations.
The first has period 0.1 days and just one in-window observation.
It fails two post-search cuts. No period is substituted.

The [extended recorder](ties.py) preserves the original list for
up to 10,000 maxima. For larger sets, `ties.first` gives the same
first result and `ties.count` gives the full multiplicity.
`ties.trials` stores one bit per trial, set for a maximum. For
each set bit in order, `ties.membership` stores one mask from
Astropy's `transit_mask`, one bit per observation with zero padding
to the next byte. Both arrays use the low bit first, XZ compression
and Base64 with SHA-256 of the raw bytes. `periods_sha256` covers the
ordered binary64 periods reconstructed from the indices. The change
applies after timing. Peak memory includes these checks.

Both workers must agree on the full record. Before accepting it,
refit every tied period with stock Astropy in blocks and reconstruct
every mask independently from the fitted phase and duration.
Use all ties when computing the secondary closest period, including
all co-winning bands. The first-peak decision and the primary outcome
remain unchanged. [Tests](../../../../tests/test_eclipse_ties.py)
compare the two encodings on the same grids, including tied bands
and corruption of a non-winning mask.

## Reproduction

In a full clean clone, use a new output path. Give the zero-based
source index and the first missing scenario index in
[the six-case sequence](../RUN.md). For the first interruption run

```sh
bash docs/benchmarks/eclipse_selection/completion/measure.sh /tmp/completion19 19 0
```

The supplementary [tests](../../../../tests/test_eclipse_completion.py)
include an observed declined period, its valid neighbor and artificial
changes to defined and undefined fields.
