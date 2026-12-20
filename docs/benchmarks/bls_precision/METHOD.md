# Do narrower frequency values change the recovered eclipse?

A fast search is useful only if it visits the intended candidates. A
floating-point format can change those candidates before the search starts.
We isolate one operation common to some GPU searches. Both fits here run
on a CPU. This experiment measures sensitivity to a numerical choice.
It gives **no measurement of GPU performance or GPU recovery**.

## Why check this?

The TESS [Quick-Look Pipeline](https://arxiv.org/abs/2302.01293)
uses a GPU search from [cuvarbase](https://github.com/johnh2o2/cuvarbase).
In revision [060d839](https://github.com/johnh2o2/cuvarbase/tree/060d839035bcc65d7c69a48a3329852a5f6d580b),
the fast search uses [binary32 storage](https://github.com/johnh2o2/cuvarbase/blob/060d839035bcc65d7c69a48a3329852a5f6d580b/cuvarbase/bls.py#L227-L254)
for [times and frequencies](https://github.com/johnh2o2/cuvarbase/blob/060d839035bcc65d7c69a48a3329852a5f6d580b/cuvarbase/bls.py#L322-L341).
Its [CUDA implementation](https://github.com/johnh2o2/cuvarbase/blob/060d839035bcc65d7c69a48a3329852a5f6d580b/cuvarbase/kernels/bls.cu#L208-L248)
also differs in phase arithmetic and binning. Its [documentation](https://johnh2o2.github.io/cuvarbase/cuvarbase.html)
describes fractional transit widths and a normalized power. The
[Astropy fast search](https://docs.astropy.org/en/stable/api/astropy.timeseries.BoxLeastSquares.html)
here uses durations in days and likelihood. These differences prevent
treating the two methods as interchangeable.

For the [Keller et al.](https://arxiv.org/abs/2105.14028) long band,
the frequency step is `0.005 / baseline_days` in cycles per day. From
64 to 100 cycles per day, neighboring binary32 numbers have spacing
2⁻¹⁷, or about 0.00000763 cycles per day. Once a baseline exceeds
655.36 days, the long-band step is smaller. Adjacent trial indices can
then map to the same number. The short band uses a tenfold larger step.
The actual collisions depend on the time span and the position of
each frequency relative to a rounding boundary.

## Controlled change

Keep the [same 33 targets](../keller_sample/METHOD.md), both full
grids, relative times, aligned magnitudes, equal weights, 8 and 13
trial widths, 10-fold phase oversampling, objectives, cut rules and
label files. For each original period vector, perform only this change.

```python
frequencies = 1.0 / periods
stored = frequencies.astype("float32")
new_periods = 1.0 / stored.astype("float64")
```

The conversion back to binary64 precedes the last division. The
reciprocal pair can also introduce a final binary64 rounding. Every
index is evaluated, even when two entries have identical new periods.
No other arrays are reduced in precision. The same Astropy and Rust
implementations search the changed grid. Production Rastropy keeps the
supplied periods. This transformation runs only in this experiment.

## Checks specified before the run

1. Compare the original grid and light-curve hashes against the
   [unrounded study](../keller_sample/README.md). Use all 428,950,215
   original trial indices and both searches on each star. Count adjacent
   equal stored frequencies. Monotone rounding makes the number of
   distinct trials exactly the original count minus this total.
2. Run stock Astropy and the accelerated Astropy call once per star,
   alternating first implementation by target index. Use fresh processes
   on a single logical CPU. Require the same eight result arrays by
   digest and layout, every maximal index, first maximum, transit masks,
   tie order, decisions and input state. Regenerate the projected periods,
   independently reconstruct maximum trials using scalar operations and
   refit them with Astropy. Any discrepancy invalidates the comparison.
   Keep times and peak RSS for audit. Single visits cannot qualify a
   speedup.
3. Compare the two frequency representations. The main diagnostic is
   how many of the **33 selected masks** change on the same observed
   epochs. Report winning band and index changes, differing maximum
   power, changes to the post-search filters and changes to first-peak
   period matches against the 15 in-range Keller Table 1 labels. Keep the
   original nominal step as the tolerance, using whichever band won for
   that run. Neither a harmonic nor a better tied peak can rescue it.
   Report each changed target. No inference about new discoveries.
4. An unchanged index can represent a different physical period.
   A changed index can still describe the same eclipse. Compare actual
   observation membership as well as the integer winner and published
   label. This is a deterministic case study of known targets, conditional
   on the [sampling and timing assumptions](../keller_sample/METHOD.md).

## Reproduce

Use Linux x86-64 and a clean checkout of the measured revision.
The short rehearsal compresses one star's time axis to six days.
Only the five full groups support the analysis.

```sh
out=$(mktemp -d)
bash docs/benchmarks/bls_precision/measure.sh "$out/test" smoke
for i in 0 1 2 3 4; do
    bash docs/benchmarks/bls_precision/measure.sh "$out/group$i" "$i"
done
```

[Run code](run.py) · [Precision checks](study.py) · [Hosted jobs](../../../.github/workflows/bls-precision.yml) ·
[Observation provenance and credits](../keller_sample/METHOD.md)
