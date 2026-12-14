# Sorting ZTF catalogs with Astropy and Rastropy

For **18,700,759 visits**, ordering by object and time and gathering
five columns took **37.23 seconds with Astropy and 2.09 seconds with
Rastropy**. That is 17.83× faster, with a paired 95% interval of
16.08–19.65×. Computing just the indices took 34.98 s and 0.55 s
respectively, a 63.80× speedup. NumPy lexsort with gathering took 13.55 s.

| Prepared task | Rows | Ordering speedup | With five gathered columns |
|---|---:|---:|---:|
| Visits, medium | 144,957 | 147.74× † | 53.23× † |
| Visits, large | 2,483,883 | 79.45× † | 19.06× |
| Visits, super | 18,700,759 | 63.80× | 17.83× |
| Detector catalog | 899,259 | 23.17× | 18.79× |
| Sky catalog | 899,259 | 10.60× | 9.80× |

† The two equivalent Astropy baselines differed by more than 5% in
these comparisons. The medium index estimate had a lower bound above
100× but its control interval was 0.984–1.277, outside the required
0.95–1.05 range. **No case passed both requirements for 100×.**
All 160 timed calls and 20 warmups matched the expected outputs.

For the two object catalogs, NumPy lexsort with gathering was the
fastest method at 116 ms and 302 ms. Rastropy took 197 ms and 430 ms.
These controls agree because the detector job specifies a stable sort
and the sky keys are unique. Substituting lexsort for an unstable sort
on tied records can change which row is selected first.

[All medians and paired intervals](METRICS.md) · [Interactive timings](timings.html) ·
[Verification and open issues](PROOF.md) · [Public-code sample](COVERAGE.md) ·
[Run with uv](REPRODUCE.md) · [Machine-readable audit](AUDIT.json)

## Use the sorting path

For a separate application using CPython 3.12 on Linux x86-64 with
glibc 2.38 or newer, the following installs the tested version combination
from the repository root into a new environment.

```bash
uv venv --python 3.12 .venv-catalog
uv pip install --python .venv-catalog/bin/python \
  docs/benchmarks/development245/*.whl \
  'astropy==7.2.4' 'numpy==2.5.5' 'scipy==1.18.1'
```

```python
from astropy.table import Table
from rastropy import accelerate_table_sort


def order_visits(visits: Table):
    with accelerate_table_sort() as scope:
        indices = visits.argsort(["objectid", "hmjd"])
        ordered = visits[indices]
    return ordered, scope.accepted
```

With `from rastropy.table import Table` or `QTable`, call `argsort`
directly. Use `visits.sort(["objectid", "hmjd"])` for in-place updates.
Astropy retains the mutation logic, including existing column views and
replacement of read-only columns. The scope temporarily changes a class
method on existing Astropy objects. Keep it on the main thread. Earlier
method aliases retain original behavior. See the [example and admission
conditions](../../table.md#sorting-catalogs) before using it in an application.

The [Rust implementation](../../../rust/src/table_sort.rs) checks whether
consecutive rows with a common identifier already have ordered secondary
keys. When that works it orders whole runs and expands the indices. A
second pass checks newly adjacent runs with the same first key. For other
layouts the kernel sorts encoded keys by stable radix passes. When the
requested sort is unstable and full keys tie, it reconstructs the
reference comparison schedule using ranks. The [adapter](../../../src/rastropy/table/_sort.py)
checks ordinary columns and the pinned runtime. Unsupported inputs stay
on the reference path.

## What the benchmark measures

The input is an [IRSA ZTF DR24 light-curve shard](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/).
The [design](design.md) specifies the data, fixed tiers and rules for
interpreting the results. The three visit tables retain every raw
measurement, including flagged points. Each observed object has one
contiguous run and strictly increasing times. These are favorable
conditions for the chronological kernel. Two object-level jobs order
by instrument and epoch count or by field and sky coordinate. They
exercise the general numeric sorter.

A and B repeat the original Astropy operation. C uses NumPy lexsort as
an explicit algorithm control. D uses the installed local Rastropy Table.
All four gather the same five columns after obtaining a permutation.
The two reported intervals start together. The order-only call is
contained in the materialization time. Neither interval includes
Parquet decoding, creation of the input table or scope entry. The in-place
method was checked for parity separately. It has no timing claim here.

The [worker](experiment.py) verifies the complete row permutation and
all gathered values against an independently derived order and a
standalone Astropy process. It checks unchanged input storage, output
class, index ownership, warnings and scoped restoration. Each measured
tier uses a new process pinned to one logical CPU. Roles rotate so
each occupies every position twice across eight paired rounds.
One warmup per role and tier is excluded. The 95% intervals come from
10,000 paired resamples. The stock controls expose noise that can
invalidate a large median. One machine and a single sky shard do not
represent all survey data.

## Evidence and limits

* [201 Rust tests](raw/rust.log), [550 sorting cases](raw/sort.log)
  and [4,461 focused tests](raw/focus.log) passed. These sets overlap
  other runs and should not be added together. The [full installed-wheel
  suite](raw/complete.log) passed 17,929 tests and 389 subtests. Two
  optional modules skipped when CCDProc was absent. The separate
  [CCDProc run](raw/consumer.log) passed 772 tests.
* [Upstream Astropy](raw/upstream.log) had 808 passes, 12 expected
  failures and one skip per mode. All 314 intercepted calls delegated.
  [Rubin Butler](raw/check-butler.log) provided 18 additional cases
  with native and fallback coverage. The real [Lightkurve search
  helper](raw/lightkurve.json) retained Astropy behavior for text keys.
* [Verification](PROOF.md) separates the 12 algebraic solver obligations,
  236,192 small numerical comparisons, full row-limit checks, executable
  state tests and remaining proof gaps. An earlier build changed C errno
  because of dtype parsing. The final build preserved it in all valid
  sorting probes. Changes to x87 instruction history remain unresolved,
  including in controls without a library call. Prior failures are kept
  in the archive.
* [The ten-project source survey](COVERAGE.md) supplied 107 names for
  examples covering 2,581 of 2,848 textual sites. Ninety of those names
  share original objects. The site percentage is neither independent
  implementation coverage nor an estimate of user workflows.
* The [wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
  and [source distribution](rastropy-0.13.0.tar.gz) are development
  artifacts. Rebuilding the latter matched all 71 installed package
  payloads. Use the [recorded hashes](SHA256SUMS) to distinguish other
  0.13.0 builds. The [project panel](../../workflow-mix.md) still has
  no qualifying full workflows out of ten. The engineering target
  remains nine.
