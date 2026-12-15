# Medium join correctness admission

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

All five prepared synthetic medium cases passed the final instrumented correctness admission on 2026-12-06. Each uses **100,000 rows per side**, seed **20261206**, the actual isolated candidate `benchmarks.workloads.build(name, 'medium', seed=..., rows=100000)` and one fresh CPU0 process. OPENBLAS/OMP/MKL thread counts are one. No larger tier, survey-file read, build, install, source edit or timing occurred. These are correctness/resource admission witnesses, not benchmark measurements, performance verdicts, project-coverage evidence or domain proofs.

## Resource admission before allocation

`preflight.json` was written using stdlib code before scientific imports or array allocations. The existing candidate runner's synthetic-join estimate is `256 MiB + n * (1024 if eight keys else 512) bytes`, with `n` rows **per side**. The eight-key estimate is **353.65625 MiB**, below the requested 512 MiB ceiling; the two-key estimate is 304.828125 MiB. The formula allows simultaneous key encodings/owned copies, indexers, control arrays and retained parity results. It is an allocation-planning estimate, not a hard process limit or proof against allocation failure.

## Independent fixture admission and gate

The script extracts the actual builder's left/right/key tuple from its pinned function closure, rather than regenerating inputs or patching the builder. Before **any** reference call, it checks exact ordinary primitive columns, matched per-pair kind/width and one-dimensional state, then independently constructs Python-int complete-key tuples and sets. This differs from the builder's NumPy structured-sort preflight and retains full uint64 precision without float promotion. Ambiguous duplicate complete keys cause refusal before a reference join. All five inputs contained 100,000 unique complete keys on each side and exactly 50,000 matching complete tuples. Thus the outer output is exactly 150,000 rows and bounded by N+M=200,000; no Cartesian explosion is possible for these admitted fixtures.

Each final worker runs exactly one full reference, candidate and named `numpy_records_searchsorted` control gate. The declared gate is the actual `benchmarks.run.assert_parity(rtol=0, atol=0)`, together with `_evaluate` category/message warning lists. Supplemental exact logical data-byte, mask-byte, stored-fill, dtype, layout/flags, metadata/order checks compare the complete outputs, covering NaN payload/bit differences beyond the declared floating gate's equal_nan comparison. Original input column identities, bytes/layout/flags, raw field identities/order, metadata and stored info-slot state are checked after each call. This is the stated ordinary input-state subset, not all Python interpreter state, every unit cache or arbitrary metadata callbacks. Per-process input-state digests include object identities and are not portable cross-process scientific content hashes.

The actual fixtures use exact `rastropy.table.Table` objects for all three calls. They are **not** pure-Astropy input-container fixtures. The public reference function is verified identical to the candidate's saved original `astropy.table.join`. Transparent reference-only spies count calls to and immediately delegate to the actual original `astropy.table.operations._get_join_sort_idxs` and `astropy.table._np_utils.join_inner`, then restore both attributes before other calls. Both original matching stages ran once per reference case. Reference and control dispatch captures are empty; each candidate records exactly one `('table.join', 'rust', '')` dispatch. The independent NumPy control performs its own structured-record union/searchsorted matching but intentionally shares the candidate's Astropy output-construction facade; it is not an independent metadata/container implementation.

## Results and identity

| Case | Output rows | Absolute whole-worker peak RSS (MiB) |
| --- | ---: | ---: |
| `table_join_multi` | 150,000 | 167.020 |
| `table_join_multi_u64` | 150,000 | 158.492 |
| `table_join_multi_eight` | 150,000 | 188.496 |
| `table_join_multi_named` | 150,000 | 165.254 |
| `table_join_multi_named_u64` | 150,000 | 174.051 |

RSS is Linux `resource.getrusage(RUSAGE_SELF).ru_maxrss`, converted from KiB. Each peak covers the **whole fresh worker**, including imports, input creation, independent uniqueness checking, all three correctness calls and retained output objects. It is descriptive only. There is no candidate/control memory comparison, isolated backend RSS claim or timing-derived conclusion.

* Candidate table source: `a27c0cc1e084109558c22cb375a5126b2c09ee4a9553bd94f422a2f11a7ec6c1`.
* Native binary before/after: `714a38aa07d3b710e44f2860bcfa4c1f097947598ec65cad17adcd0d61533ff5`.
* Full candidate implementation/benchmark/lock source inventory before/after: `f0c58f5bdd386ee46aeaf9f0edbe280787043ea0c2a09d956a505f3029782c07`.
* Final admission script, checked unchanged across each worker: `e60f6dc4a9811470632b26dc13a5739f8d35edf60ee2a030beae7887135beda7`.

Each case JSON includes actual row counts, per-key dtypes, fixture description/metadata, loaded origins, runtime versions/build information, all source-file hashes (including benchmark helpers/gate), before/after source/native identities, actual dispatch, warning lists, output descriptors/hashes and RSS scope. `source-before.json` supplies the coordinator inventory; every worker matches that identity and rechecks it after all calls. This guards stable-source admission, not adversarial transient changes. `SHA256SUMS` covers the final evidence recursively except itself.

## Retained execution history and limitations

The initial harness required an exact Astropy Table and stopped before any reference/candidate/control call because the actual builder deliberately creates the exact Rastropy Table subclass. `initial-harness-typeguard-*` retains that harness failure. Correcting the exact expected class did not change the fixture, implementation or parity comparison.

`pass01/` preserves a first successful five-case correctness pass (script, results and logs) that captured candidate dispatch but not reference/control dispatch. The parent requested explicit baseline/control dispatch and original matching-stage verification after that pass had completed, so the final pass adds those observations. There are therefore **two successful correctness calls per backend per case in total**, one per fresh-worker pass, plus the initial zero-call harness failure. No timings, warmups, repeated timing samples or performance/noise conclusions were produced in either pass. The separate source snapshots make this instrumentation change reviewable.

The expanded evidence establishes empirical parity for these five deterministic medium-sized synthetic inputs under pinned Astropy7.2.4/NumPy2.5.5 and the recorded source/native binary. It does not extend the admitted library domain, prove all metadata/error/alias/finalizer/resource state transitions, establish full observed-survey correctness, measure speed or memory advantage, or establish downstream project/workflow coverage. Existing source-level integer ordering/equality arguments remain conditional arguments rather than machine-checked proofs.
