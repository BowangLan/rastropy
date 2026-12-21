# Does an ARM64 eclipse search benefit from screening windows?

The first [Astropy 8 cost study](../astropy8_cost/METHOD.md) used an
unweighted dense search on public ZTF photometry. Its Apple M1 virtual
machine showed little separation between the times of Astropy and the
published preview. The stock repeat missed the registered stability
cut. The x86 preview can avoid many full scores. The ARM64 preview
evaluates them individually to keep the arithmetic of the ARM64
Astropy binaries.

This follow-up concerns the same API. Can the ARM64 build save CPU
time on the same observed full grid, with the same answer? We saw the
Apple and x86 results before choosing this question. We have run local
Rust checks under ARM emulation. No time from an emulator or from the
previous experiment enters this comparison. Freeze this plan with the
first candidate before measuring on the native machines.

## Search and acceptance checks

Use the [original J1637+4917 observation file](../keller-bls/j1637.csv).
Keep the first 365 days, good photometry flags and the same band
adjustment. Test **837 measurements, 6,535,967 periods and 13 durations**
with the fast likelihood implementation, unit weights, oversampling 10
and one worker. Use the [unchanged timed function](../astropy8_cost/worker.py)
and the [same acceptance checks](../eclipse_grid/worker.py). The exact
periods, inputs, model, result columns, winning index, selected exposures
and transit mask must match the first stock run on that host. Keep both
equal maxima. Check dtypes, output layout, input mutation, warnings,
active route, worker count and binding restoration. Failure invalidates
that host's speed comparison.

Run on Linux ARM64 and Apple Silicon in separate jobs. Use CPython
3.12.16, Astropy 8.0.3 and NumPy 2.5.5. Build the candidate with uv,
Maturin and the release Rust toolchain. Download the [previous public
wheel](../../releases/timeseries8-20261221-7e4200f/timeseries.txt).
Verify the installed files of both wheels, including the native
extensions. Require identical Astropy module hashes on the same host.
Keep the existing ARM64 checks on the C implementation and floating-point
mode. Require a single logical CPU on Linux and one worker on macOS,
where the scheduler can change cores.

Before timing, check both objectives on the [likelihood](../bls_screen/stress.py)
and [depth SNR](../snr_screen/stress.py) corpora. Run 8,192 generated
grids per objective. Require every defined binary64 result in all seven
arrays to agree byte for byte with the matching Astropy C extension.
A grid with any no-fit period must delegate. Recheck the valid subgrid.
Unspecified no-fit fields cannot define a parity target. Retain the
counts on each architecture. Repeat these checks separately on the full
Astropy 7.2.4 build. The [rounding argument](PROOF.md) concerns rejection
relative to the scalar scorer. The corpus is an empirical test of the
implementation and of the surrounding arithmetic.

## Timing

Keep the publication comparison separate from the implementation
comparison. Use the following six processes per round.

| Role | Installation | Call |
|---|---|---|
| stock, control | Earlier preview environment | Astropy, no Rastropy import |
| preview, prior | Earlier public preview | Same Astropy call inside the single-worker scope |
| rust, repeat | Candidate built from the measured commit | Same call and scope |

Use one unscored warm-up round in that order followed by six complete
rounds. Each arm visits each position exactly once in the scored rounds.
Each ordered pair occurs exactly once as neighbors within a round.
[The schedule](study.py) uses cyclic rotations of offsets 0, 1, 5, 2, 4,
3 with one fixed randomization of arm names and round order. Each visit
uses a new interpreter. Record nanoseconds for process CPU and elapsed
time from entering the scope or stock context through computing the peak
and leaving the context. Exclude preparation, downloads, imports and
validation. Record process high-water memory immediately after the
search. No retries of timed rounds. Keep partial journals on failure.

The primary comparisons are **stock / rust**, separately on each
machine, using process CPU time. Also compare **preview / rust** and
**stock / preview** on these same hosts and report elapsed times.
Summarize each time by its median, then the within-round ratios and
differences by their medians. Use the [existing paired procedure](../record_checks.py)
with 10,000 resamples of whole rounds, NumPy `default_rng(4172026)`
and linear 2.5th and 97.5th percentiles. Require both repeat ratio
intervals entirely inside [0.95, 1.05] for each comparison and clock.
Otherwise show the measurements without claiming a gain or loss.
Call a gain only above 1.05 with the lower endpoint above one.
Call a loss only below 0.95 with the upper endpoint below one.

This measures one target on two hosted computers. Six rounds give
limited resolution. Speedups from different experiments do not compose.
No timing inference transfers to weighted grids, other processors, the
Astropy 7 build or survey recovery rates. The [original interpretation
and data credits](../keller-bls/README.md) still apply.
