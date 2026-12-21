# How many eclipse periods fit in an hour?

In a replay with one CPU hour, Astropy reached eight known binaries.
Rastropy reached all 33 in the same order. Among the eight both searched,
they matched the same two published periods. **Three more matches
came from reaching more stars.** Given time for all 33, Astropy
found exactly the same five.

The [follow-up with two Rust builds](../bls_screen/README.md)
repeats the same search on fresh hosts. It compares Astropy and
both builds on each star and preserves all the outcomes below.

<picture>
  <source media="(max-width: 640px)" srcset="budget-mobile.svg">
  <img src="budget.svg" alt="Both full grids for 33 binaries took 239.9 CPU minutes with Astropy and 31.4 with Rastropy. At one hour Astropy finished eight with two matches. At two hours it finished sixteen with two matches. Rastropy finished all 33 with five matches at both budgets. At four hours both finished all 33.">
</picture>

[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/keller_sample/compare.html)
and open the file locally. Drag the time limit, select any star and
fold its observations at the winning period, an equally high peak or
a published value. The published periods never enter the search.

[All 33 results](REPORT.md) · [Frozen design](METHOD.md) ·
[Observation times and magnitudes](epochs.csv) · [Data provenance](provenance.json) ·
[Astropy and Rastropy code](../../../examples/keller_population.py)

## What changed?

We used public ZTF measurements of every binary in
[Keller et al. (2022), Table 1 and Tables A3–A4](https://arxiv.org/pdf/2105.14028).
For each star we ran Astropy's fast Box Least Squares likelihood on
both full period grids, from 0.004 to 0.1 days. The observed time
span sets the step size. Both implementations tested **428,950,215
periods** in total, including both bands at their shared boundary
when present.

```python
# Original Astropy, given a model, trial periods and durations
reference = model.power(periods, durations, objective="likelihood",
                        method="fast", oversample=10)

# Identical public call, with Rastropy's Rust search enabled
import rastropy as rt

with rt.accelerate_transit_search(workers=1) as scope:
    result = model.power(periods, durations, objective="likelihood",
                         method="fast", oversample=10)

print(scope.accepted, scope.declined, scope.restored)
```

[Astropy's compiled search](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/methods.py)
and the [Rastropy implementation](../../transit-search.md) returned
matching fingerprints for every period grid, all seven fitted arrays,
every tied peak and its observation mask. All 132 accelerated power
calls used Rust. Each scope restored the original binding. This is
empirical agreement on the recorded inputs. The
[algorithm and parity limits](../../transit-search.md) apply outside this sample.

| Total over 33 stars | Astropy | Rastropy |
|---|---:|---:|
| CPU minutes, first run | 239.85 | 31.36 |
| CPU minutes, repeat | 239.20 | 31.19 |
| Sum of elapsed minutes, first run | 239.89 | 31.36 |
| Maximum worker RSS across both runs | 893.3 MiB | 985.2 MiB |

The batch was **7.65× faster** by total CPU time. The paired 95%
interval is 7.51–7.78.
Peak memory grew by about 92 MiB. Time includes reading local data,
cuts, model and grid construction, both power calls and extraction of
the first peak and its mask in each band. It excludes imports, network
access, checking other ties and matching to publications. Five runners
each compared the same target on one logical CPU. Totals add individual
search times across those runners. Both implementations' repeats passed
the [stability test](REPORT.md#same-two-grids-one-logical-cpu-per-search).
The one-, two- and four-hour comparisons replay the measured costs
in one prespecified shuffled order. Another ordering could reach
different stars.

**Which observations changed at lower precision?** The
[rounded-frequency experiment](../bls_precision/README.md) repeated
these trial positions with frequencies stored in 32 bits. The same
five periods matched and six stars changed eclipse membership.

## Where did the other periods go?

A match requires the **first** highest peak across both bands to be
within one frequency step of the reference, before any cuts. The
step varies with the baseline and band. There is no manual choice
among equal peaks. A miss under this rule can still be scientifically
interesting.

* **Table 1.** Five of 18 matched. Three labels are beyond the
  search range, leaving **5 of 15** in range. In four more cases
  an equal maximum met the tolerance. All of these ties selected
  exactly the same observations as the first maximum for that star.
  For [J0609+3652](target07.json) the first peak missed by 5.53
  steps. Another of the six equal peaks was 0.53 steps away.
* **Before and after screening.** Twenty-nine stars passed our initial
  cuts and 24 passed both stages. One of the five direct matches,
  [J1724+6044](target14.json), passed the final cuts but its variance
  divided by mean squared error was 1.32, below 1.5. Searching it
  anyway gave a first peak 0.61 steps away. Supplying already known
  binary positions tells us little about the extra false alarms that
  a looser search would produce.
* **Table A3.** None of the nine matched the printed values directly.
  For [J1901+5309](target25.json) the same first peak lies 693
  steps from 0.02820 days and only 0.11 steps from the more precise
  2,436.10817 seconds in [Burdge et al. (2020), Table 3](https://arxiv.org/pdf/2009.02567#page=11).
  [J0722−1839](target20.json) is 0.48 steps from twice its Burdge
  frequency. The [rounding and drift calculations](INTERPRETATION.md)
  are exploratory. They do not change the original scores.
* **Table A4.** None of the six matched the Burdge periods directly.
  Every winning duration exceeded half its period. None passed the
  final cuts. Keller et al. report that these positions were absent
  from the original input catalog. A faster search alone could not
  have supplied those positions.

These are current public measurements within the DR3 observing windows.
They can differ from the original release. We used 20,879 observations,
including 275 with source warnings, and gave all measurements equal
weight. We used our own explicit implementation of the cuts and no
visual vetting. In the [earlier single-band study](../eclipse_grid/README.md)
the first peak for J1637+4917 missed by 1.22 steps. The longer window
here includes 897 observations of that star and its unique maximum
is 0.19 steps away. Neither number is a survey recovery rate.

## Reproduce the comparison

From the project root in a full clone, use the locked environment to
rebuild every grid, check the recorded hashes and regenerate the
tables and plots in memory. This works without downloading photometry
or repeating the full searches.

```sh
uv sync --locked --python 3.12.16 --extra timeseries
uv run --locked --no-sync python -m docs.benchmarks.keller_sample.charts --check --git --grids
uv run --locked --no-sync pytest -q tests/test_keller_sample.py tests/test_keller_results.py
```

The offline checks reconstruct tied masks and verify the saved
periodogram digests against the [hosted records](https://github.com/BowangLan/rastropy/actions/runs/50661074506).
Only repeating the searches recomputes every fitted array. To try
one star with the current checkout, use

```sh
epochs=docs/benchmarks/keller_sample/epochs.csv
uv run --locked --no-sync python -m examples.keller_population "$epochs" J1724+6044
uv run --locked --no-sync python -m examples.keller_population "$epochs" J1724+6044 --rust
```

For the measured version use a clean checkout of
[61d7e06](https://github.com/BowangLan/rastropy/tree/61d7e068c9e2af87f06fa2e6cba9cbe0d26eadfd)
with Linux x86-64 and the [hosted toolchain](../../../.github/workflows/keller-sample.yml).
Run `bash docs/benchmarks/keller_sample/measure.sh /tmp/binaries-0 0`
once for each index from 0 to 4, changing both the fresh output path
and the final argument each time. Keep the output files separate
from the archived results. New hardware and clocks will differ.

See the [method and data credits](METHOD.md#data-credit) for the
Zwicky Transient Facility and NASA/IPAC IRSA.
