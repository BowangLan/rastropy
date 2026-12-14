# DESI equivalency measurement design

Keep all attempts. Use original Astropy and Specutils without importing
Rastropy in the reference process. Capture full input/output digests,
array layout and units, including mask, uncertainty and target metadata.
Check both official FITS file digests at entry and exit of each worker,
verify every paired TARGETID and use the actual Redrock redshift for
rest wavelengths. Require equality with the recorded reference in a
separate installed-wheel pass including dispatch before timing.

Use three prefix sizes (64, 512 and the entire eligible set). Join the
B/R/Z arms at 5,780 and 7,570 Angstrom by taking exactly one side of
each overlap. Use all rows for the flux and Specutils comparisons. Use
positive redshifts and ZWARN equal to zero for the rest conversion and
file pipeline. These are workload cuts. Keep arm masks and the invalid
inverse variance mask in the Spectrum. Use infinite uncertainty where
the inverse variance is invalid. Each flux array starts from the scaled
unit in the FITS BUNIT header.

Compare four calls per size in fixed order. The prepared flux conversion
calls Quantity.to with spectral_density and a shared axis. The prepared
rest wavelength grid calls Quantity.to_value with spectral. The prepared
Spectrum calls with_flux_unit, including its deep copy and uncertainty
conversion. The pipeline opens and closes both local files, selects rows,
combines the arms, prepares uncertainties, constructs a Spectrum and
calls with_flux_unit. It returns the product in memory. No fitted
redshifts or science inferences are computed.

Use one process pinned to CPU 2 with one numerical thread and hash seed
zero. Other validation can run on the other CPUs. Files may be warm.
Use one full warmup for every role followed by six rounds covering all
permutations of Astropy, an identical Astropy control and the scoped
candidate. Include entering and leaving the scope. Check the outputs of
every call against the reference after timing, check the preparation
arrays again at the end, and record dispatch only on warmups. Collect
garbage outside each trial. Do not replace outliers or retry timing.

Compute ratios of median wall times with 95% paired percentile intervals
from 10,000 resamples of six complete rounds, NumPy default_rng seed 234.
Also report process CPU and cumulative peak process RSS. Use the earlier
exploratory rule requiring an A/A point ratio in [0.95,1.05], a change
larger than both 5% and twice the A/A deviation, and a speed interval
excluding one. Separately check whether the entire A/A interval lies
within [0.95,1.05] and the lower speed limit reaches 100×. These
experiments supply no complete project vote.
