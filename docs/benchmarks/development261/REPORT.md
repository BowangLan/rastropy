# Adaptive event tables from Fermi LAT

**Zero of nine measurements qualified for a 100× claim.** Three
speedup intervals lay entirely above 100×, but every pair of independent
stock Astropy controls exceeded the predeclared variability limit. The
ratios below describe this machine and run. All 180 worker records
matched the checked stock outputs in their respective cells.

[Method and reproduction](METHOD.md) · [Checks](CHECKS.md) ·
[Mathematical argument and limitations](PROOF.md) ·
[All 36 measurements](METRICS.md) · [Interactive comparison](results.html) ·
[Raw records](raw/photons.jsonl) · [Machine-readable summary](summary.json)

## From a warm FITS file to a table with units

The table shows the largest size of each analysis. A and B are
independent stock processes. C uses the original Astropy imports
inside `rastropy.accelerate_bayesian_blocks()`. Medians include FITS
opening and closing, preprocessing, choosing boundaries, counting and
constructing the returned `QTable`. Intervals use six paired rounds.

| Analysis | Input photons | Fit coordinates | Blocks | A | B | C | A/C and 95% interval | Stock A/B interval |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Arrival times | 32,768 | 32,768 | 12 | 20.541 s | 19.753 s | 52.31 ms | 392.67× [341.65, 416.19] | 0.985–1.099 |
| Energy | 32,768 | 32,749 | 26 | 18.321 s | 18.684 s | 50.03 ms | 366.19× [296.50, 413.83] | 0.949–1.111 |
| Complete minutes | 3,776,789 | 8,497 | 1,836 | 2.975 s | 3.071 s | 544.20 ms | 5.47× [4.96, 5.70] | 0.889–1.025 |

The smaller cases illustrate how much the input distribution matters.
At 2,048 photons arrivals measured 21.97× and energy 24.29×. At 8,192
they measured 94.15× and 112.03×. Repeated energies share a cell.
On the full file the minute analysis discarded 62 events in the final
incomplete bin, retaining 3,776,727. Selecting blocks took a median
2.354 s in A and 3.477 ms in C. Reading and preparing the data still
took 540 ms in C. The ratio of those partition times alone would give
a misleading picture of how long the analysis takes.

## Limits

The [untimed large-input checks](CHECKS.md#tests-beyond-the-timed-unbinned-range)
cover separate unbinned time and energy series of 1,048,576 and 2,000,000
events. At the larger size the arrival search found 696 blocks on two
million distinct times. Energy gave 117 blocks on 1,952,916 distinct
energies. None of 18,098,579 individual boundary edits improved the
penalized Astropy score across these four partitions. Restricted searches
covering 144,119,877 transitions selected identical boundaries. A second
full-grid algorithm independently evaluated 127,633,918,802 segments
across the four inputs. Its [recovered edges](CHECKS.md#tests-beyond-the-timed-unbinned-range)
matched exactly. A full unpruned Astropy search was not run at these sizes.

The inputs overlap. These are exploratory detector products and cannot
be interpreted as source fluxes. A separate check compared plots from
four H.E.S.S. observations using Gammapy. None of these tasks meets the
criteria for a complete [project workflow](../../workflow-mix.md).
The qualifying count remains zero of ten, with nine required.

The [separate follow-up](CONFIRMATION.md#diagnostic-outcome) used a
disjoint slice of 16,384 photon energies. After interruptions, all 72
diagnostic rounds were recorded. The ratio of medians was 225.48×,
but the stock interval of 0.979–1.063 exceeded the upper limit of 1.05.
This series is ineligible for a speed claim and leaves the nine original
measurements unchanged.
