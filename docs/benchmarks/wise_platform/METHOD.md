# Can we reproduce a WISE candidate file on another CPU?

The [public wheel checks](../doctor_check/README.md) found exact
agreement within each installation on the 823 WISE sources. For the
same Python 3.11 x86-64 build, the Astropy 8 wheel test and its public
download test gave different CSV hashes. The two results match the
previously published [NumPy conversion experiment](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer).
The Apple Silicon file matched neither. We know these results in
advance. Here we investigate the cause and whether a reproducible
input fixes the difference. This is a diagnostic, without timing.

## Fixed comparison

Use the [same 317,755 measurements and source list](../infrared_survey/METHOD.md),
the full public preview with Astropy 7.2.4, Linux x86-64, Linux ARM64
and Apple Silicon. Test CPython 3.12 on all platforms. Include 3.11
on x86-64. Record NumPy's active implementation for binary64 power
where available. On x86 also try disabling the three recorded AVX-512
feature groups in a fresh process. This switch applies to all NumPy
calls in the process and can leave a host unchanged. Keep the machine
defaults for every other process. The within-process comparison of
two archived tables changes only the input fluxes.

1. Run the unaltered exposure selection, conversion, coaddition,
   segmentation and detection. Archive the outputs of NumPy's power
   function for both bands, with the input magnitudes and selection
   authenticated by their hashes. Cross-check the saved conversion
   by reconstructing every prepared visit. If the power implementation
   is not reported on a platform, retain this limitation.
2. Use the previously recorded **default** and **restricted** conversion
   tables from the [earlier x86-64 study](../infrared_survey/power.json).
   Replace only the values of the magnitude-to-flux conversion.
   Regenerate coadds including their uncertainties on each machine.
   Measure agreement with the corresponding reference at every step.
3. For each preparation, run unmodified Astropy first and the scoped
   Rust calculation next. Require the same binding before and after,
   unchanged inputs, 1,610 Rust fits and byte-identical outputs on the
   same machine. Include boundaries, baseline states, high-visit masks,
   variability decisions, peak dates and scores. Save candidate CSVs
   and hashes. A machine disagreement on any of these quantities is
   a finding even if the number of candidates stays constant.
4. Compare the 823 decisions and each selected candidate across
   preparations. Count any change in bright visits, selected runs,
   dates or variability cuts separately from changes to numerical scores.
   Report differences relative to the original x86-64 default scores.
   If common exposure fluxes do not give identical files, locate the
   first observable difference.

Use no labels to decide which file to keep. More accurate rounding of
an intermediate value need not affect detection. This experiment
cannot identify unrecorded CPU features of earlier hosts or establish
that an arbitrary new data set is insensitive to small changes.
