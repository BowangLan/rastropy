# Follow-up comparisons

Run after the primary workloads with the independently locked consumer
environment on CPU 0. For each catalog compare the same warmed full file
through Astropy's PyArrow engine and through the scoped ASCII reader,
six alternating pairs. Use one compute thread and one I/O thread. Record
visible values, masks, metadata, storage layout and hidden data separately.
Calculate the ratio of wall medians and 10,000 paired bootstrap resamples
with seed 231. Keep single diagnostic calls through pandas and io.ascii.
Report failures and semantic differences. These are alternative interfaces
and have no bearing on the A/A timing screen.

For the two Specutils examples, use an already extracted table. Time an
overwrite followed by Spectrum.read in all six reference, control and
candidate orders on one CPU, after one warm-up each. Include entry and
exit from the scope. Compare every result with the saved untimed examples.
Apply the original estimator with all six rounds in a single bootstrap
stratum. Report both the accelerated and delegated examples, including
any overhead. Do not include these small, short tasks in the project mix.
