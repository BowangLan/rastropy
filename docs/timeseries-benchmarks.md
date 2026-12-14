Run the eight fixed time-series presets with the repository environment and a
release Rust extension:

```sh
uv sync --locked
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -m benchmarks.timeseries --list
uv run --locked --no-sync python -m benchmarks.timeseries --all --fetch-kepler --output benchmark-results/local-timeseries
```

`--fetch-kepler` explicitly downloads one checksum-pinned, immutable official
Astropy-data file. Use `--kepler /path/to/the/original.fits` for an existing copy.
Generated presets require neither flag. Choose one preset with `--case NAME`;
every output directory must be fresh. Cases run serially in isolated children,
with one CPU and one numerical thread. The default CPU is the first allowed CPU;
`--cpu` can select another allowed CPU.

| Preset | Input | Timed boundary |
| --- | --- | --- |
| `kepler14280_nanmedian_operator` | Original Kepler file, all 14,280 rows and 20 fields | Full public aggregation, explicit median, 20-minute bins |
| `kepler14280_nanmedian_read_operator` | Same untouched observed input | Original FITS reader plus full public aggregation |
| `generated100k_nanmedian_public` | 100,000 rows; dual-JD Time, float32 flux, float64 error, integer quality | Full public aggregation with 10-second bins |
| `generated1m_nanmedian_public` | Same generated schema, 1,000,000 rows | Same complete public boundary |
| `generated100k_default_public` | Exact same 100,000-row input as the median case | Full public default mean; original optimized reducer retained |
| `generated1m_default_public` | Exact same 1,000,000-row input as the median case | Same default boundary, subject to reference resource admission |
| `super10m100k_nanmean_component` | 10,000,000 generated float64 rows, 100,000 unequal groups | Private `downsample.reduceat` mean component |
| `super10m100k_nanmedian_component` | Same generated rows and partition | Private median component |

The super cases include groups longer than 4,096 rows. They are component
measurements, not complete public TimeSeries workflows or observed catalogs.
No case removes quality-flagged rows or all-NaN columns. Only the observed
recipe installs its exact original all-NaN warning-ignore rule. The default
public presets retain Astropy's optimized mean reducer and accelerate upstream
gap/index operations. These eight presets do not exercise Lightkurve's
captured original function and subclass. The separate [original-import
Lightkurve benchmark](lightkurve-benchmarks.md) uses an explicit pipeline scope
and retains its own evidence; it does not change these historical results or
complete the selected Kepler-69 transit workflow.

Three complete A1/A2/R correctness preflights precede one warmup per role and
12 timing rounds. Each of the six role orders appears twice, shuffled with
seed 20261209. Every one of the 42 outputs is retained and compared to A1:
numeric bytes, NaN payloads, signed zeros, masks, units, dual-JD Time and ordered
metadata. Input hashes/state and source/runtime identities are checked outside
clocks. Candidate clocks include fresh applicable scope construction, entry and
exit. Default R constructs no reduction scope. Public R must record two actual
native indexed gathers and a gap/no-gap decision on the complete input; a
passively installed wrapper cannot pass. Private components retain only their
original reduction scope and do not count as whole-pipeline reach.
Content-addressed NPY storage preserves bytes while deduplicating equal arrays.

Reports retain wall, process and thread clocks plus runtime diagnostics. No
sample is dropped or adjusted. The 2,000 paired bootstrap resamples use exact
rational medians and percentile endpoints. The **entire A/A 95% interval** must
fit inside [0.95, 1.05]; a 100× local indicator also requires the speed interval's
lower endpoint to reach 100. A large point ratio cannot override failed parity,
an unstable A/A comparison or an incomplete run.

The local controller samples descendant RSS, caps each child at 384 MiB and
1,200 seconds, and retains cleanup/violation records. Sampling is not continuous
kernel memory enforcement. A conservative post-preparation memory estimate and
actual process highwater provide additional checks. There is no automatic
retry, reduction of input sizes or substitution for missing observed data.
Artifacts are bounded at 512 MiB per case, including at most 480 MiB of NPY
blobs. Partial evidence survives failures.

Exit status 0 means the local comparison completed, 1 indicates failure or an
incomplete case, and 2 indicates unsupported cases without a failure. Inspect
each full A/A interval separately. `publication_qualified` remains false:
source-bound published evidence additionally uses an independent byte reader
and an externally closed process-tree receipt. The
[gap/index report](benchmarks/development201/REPORT.md) retains fresh full-output
comparisons and source-bound local measurements. The
[earlier reduction report](benchmarks/development200/REPORT.md) retains its
separate fixed matrix and original 1m median resource refusal unchanged. New
candidate-only 1m median/default checks completed, but have no reference-output,
A/A, A/R or speed qualification. The old median refusal does not prove default
mean also refuses. Running a preset is not evidence that its reference fits;
failed and unsupported cases remain in the matrix without a smaller substitute.

The [downsampling contract](downsampling.md) lists the supported domain and
unresolved proof obligations. Finite output comparisons do not prove universal
equivalence, full hidden-state parity, population coverage or the project's
100×/90% target.
