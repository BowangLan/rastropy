# How much opportunity did each pair have to trigger the detector?

We identified a coverage imbalance while checking the input FITS
file. This secondary analysis was added **after** reading the
exposures and preparing visits and **before** evaluating flare flags
on the comparison sources. We knew the original host results.
The [primary outcome](METHOD.md#original-observations) and search
program are unchanged.

All 582 comparison positions have archived data. Only 278 have
at least two visits after quality cuts and stacking, compared with
565 hosts. A flare flag requires two visits above baseline.
A sample with fewer visits offers fewer chances to see a flare.

## Trace the losses

Report the exposure count and number of sources with at least one
remaining observation at each step, in both halves of the FITS
input. Start with all exposures, apply the observation date, the
association and the nearest-row rules. Show the remaining quality
tests in this order.

1. For NEOWISE, require A or B in each band, positive frame quality
   and a positive image quality factor. AllWISE rows skip this test.
2. Require `cc_flags` of `00` in the first two bands.
3. Require a finite W1 magnitude and an error greater than zero and
   no larger than 0.2 mag. Apply the same test for W2 next.
4. Keep only visits with three or more accepted exposures.

These counts depend on the order of the cuts. Check the final
exposure indices and visit lengths against the original program.
As context show the median W2 error on the NEOWISE exposures before
quality cuts, among those with a finite error. This is an
exposure-weighted summary, so a well-observed object contributes
more than a poorly observed one. It cannot identify the physical
cause of the coverage difference.

## Separate inspection workload from opportunity

For each of the following nested subsets, show the number of pairs,
the number of leads in each arm and the four paired outcomes. Use a
pair only if **both members** meet the same requirement. Count the
individual visits of each member and require the listed minimum.

- All matches, including empty series. This remains the primary analysis.
- At least two visits, enough for the two fits.
- At least four visits, enough to place a two-visit interior injection.
- At least eight visits.

Also show the number of leads out of the fit-eligible sources in each
arm separately. Use simple counts and percentages. Keep the original
injections, dates, labels and decision thresholds for every comparison.
These subsets condition on post-selection data quality. They change
the question and cannot establish a false-positive rate, an unbiased
contrast or what an unobserved light curve would have shown.
