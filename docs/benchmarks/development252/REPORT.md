# Converting repeated NEOWISE exposures to TDB

On 4,498,894 NEOWISE detections, changing the Time import reduced the
median from **106.46 seconds to 0.958 seconds** from file open through
a TDB MJD column. The median gain was **111×** and its 95% interval
was **88–129×**. The interval crosses 100×. Only the scale conversion
on this largest sample cleared the prespecified 100× threshold.

**Integration status** remains open. One legacy binning test failed
its processor-state check. Read the [failure and controls](INTEGRATION.md)
before using this development build. The time comparisons passed their
separate checks. Zero of ten [whole projects](../../workflow-mix.md)
qualify and the share of all astronomers' work remains unknown.

[Interactive comparison](timings.html) · [All intervals](METRICS.md) ·
[Design and data](design.md) · [Correctness and limits](PROOF.md) ·
[Audit](AUDIT.json) · [Reproduction](REPRODUCE.md)

## How to use it

```python
from rastropy.time import Time

def convert(mjd):
    return Time(mjd, format="mjd", scale="utc").tdb.mjd
```

To keep imported Astropy classes and aliases unchanged, wrap that
same expression in `with rastropy.accelerate_time_scales():` after
`import rastropy`. Use a fresh Time object to time the conversion.
Repeated accesses to the same object's `.tdb` use Astropy's cache.
The [time guide](../../time-scales.md#repeated-exposures) gives the limits.

Many detections have exactly the same frameset time. There are only
1,338 such times across these six files. Rust groups by the exact
two-part date. Astropy and ERFA convert the representatives with the
same observer, then the scale path expands both Julian-date words
and the TDB correction into original row order. The change speeds
up a time scale transformation. A barycentric photon arrival calculation
would require additional corrections.

## Results

Each cell gives the median speed ratio against stock Astropy. Brackets
give the paired bootstrap 95% interval for the import change.

| Data | File through output | File through output with scope | First `.tdb` access |
| --- | ---: | ---: | ---: |
| NEOWISE 100,000 | 88.8× [83.4, 96.4] | 80.6× | 183.1× [171.9, 197.6] |
| NEOWISE 732,246 | 110.4× [85.9, 126.7] | 102.1× | 243.3× [153.6, 275.8] |
| NEOWISE 4,498,894 | 111.1× [88.2, 128.5] | 106.2× | 236.0× [208.1, 282.2] |
| Fermi 32,768 | 1.16× [0.98, 1.20] | 1.11× | 1.15× [0.98, 1.20] |

On the largest sample, conversion alone took 102.17 seconds in
Astropy, 433 milliseconds with the import change and 410 milliseconds
with the scope. Both comparisons with stock met the
screen. The scoped ratio was 249× [207, 274]. Both share the same
implementation, data and reference. The stock repeat intervals on
the smaller samples exceeded the allowed variability, so their
conversion ratios do not qualify. There is no conclusive gain or loss
on the Fermi event control. Its timestamps were all distinct.

If only the numeric column is needed, manual NumPy deduplication
before constructing Time is a strong baseline. It took 813 ms on
the largest file group. Its file-to-output comparison with either
Rastropy path was inconclusive. Starting with an in-memory column,
manual deduplication was faster, taking 666 ms against 913 ms for the
new import and 865 ms for the scope. That program builds only compact
Time objects and expands the final numbers. The ordinary Time
expression preserves the full cached objects and offsets.

## Interpreting the evidence

All 200 measured calls and 20 warmups matched the expected field
digests. The [raw measurements](raw/measure.jsonl) include individual
times and checks. The measuring process peaked at 743 MiB, including
checks. The timings are single-CPU warm-file observations.
Samples overlap and the control uses a different instrument and
format. The separate [upstream tests](INTEGRATION.md#additional-checks)
and the [index proof](PROOF.md) address different questions.
They do not establish universal equivalence.

The [selected inventory](../../api-inventory.md) now contains 41 guarded
entries, 29 partial entries and 33 that delegate. The distinction
matters for a drop-in accelerator because Astropy remains a dependency.
The [public source scan](../development229/SURVEY.md) measures static
call-site coverage separately. Neither count supplies a population
estimate for speed or feature use.

To check full integration status independently, run
`uv run --locked --offline --no-sync python -B docs/benchmarks/development252/verify.py --strict-suite`.
This archive records a nonzero exit. The ordinary audit checks the
evidence including the failure.
