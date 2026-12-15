# Measured benchmark results

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

These are measured cases on the recorded host, not a 90% workflow-coverage study.
Generated fixtures are synthetic unless marked observed. Each speedup compares
the same public workflow to Astropy; fallbacks remain visible. Full raw samples,
A/A controls, source hashes, build metadata and RSS live in the linked JSON files.

## Resource_guards

Raw results (archive file `resource_guards.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| table_join_multi | — | skipped | — | — | — | — |
| table_join_multi_u64 | — | skipped | — | — | — | — |
| table_join_multi_eight | — | skipped | — | — | — | — |
| table_join_multi_named | — | skipped | — | — | — | — |
| table_join_multi_named_u64 | — | skipped | — | — | — | — |
| table_join_linear | — | skipped | — | — | — | — |
| table_join_linear_named_u64 | — | skipped | — | — | — | — |
| ztf_object_join | — | skipped | — | — | — | — |
| ztf_object_join_io | — | skipped | — | — | — | — |
| ztf_epoch_join | — | skipped | — | — | — | — |
| ztf_epoch_join_io | — | skipped | — | — | — | — |

## Missing_input

Raw results (archive file `missing_input.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| ztf_object_join | — | skipped | — | — | — | — |
| ztf_object_join_io | — | skipped | — | — | — | — |
| ztf_epoch_join | — | skipped | — | — | — | — |
| ztf_epoch_join_io | — | skipped | — | — | — | — |

## Observed_large

Raw results (archive file `observed_large.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| ztf_object_join | 524,288 | rust | 21.82× | 15.03–27.70× | 0.909 | inconclusive |
| ztf_object_join_io | 524,288 | rust | 2.24× | 1.69–2.47× | 1.029 | faster |
| ztf_epoch_join | — | skipped | — | — | — | — |
| ztf_epoch_join_io | — | skipped | — | — | — | — |

### Named algorithm controls

These ratios compare Rastropy with the named NumPy or existing Astropy FFT alternative, rather than attributing the public Astropy speedup to Rust alone. Intervals describe paired comparisons; there is no separate control/control noise screen or performance verdict for these alternatives.

| Workflow | Elements | Named control | Control median | Control speedup vs Astropy | Rastropy speedup vs named control | Paired 95% interval | Parity |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| ztf_object_join | 524,288 | numpy_records_searchsorted | 11.289201s | 0.39× | 56.14× | 38.65–77.31× | passed_on_benchmark_input |
| ztf_object_join_io | 524,288 | numpy_records_searchsorted | 14.481844s | 0.52× | 4.26× | 3.50–5.43× | passed_on_benchmark_input |

descriptive paired comparison; no separate control/control noise screen

Accelerator routes in this **selected, unweighted corpus**:

- catalog: 2/2 cases use Rust (including mixed routes).

These counts are not astronomer-population coverage or speedup claims.

## Observed_medium

Raw results (archive file `observed_medium.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| ztf_object_join | 131,072 | rust | 36.28× | 29.01–42.34× | 0.925 | inconclusive |
| ztf_object_join_io | 131,072 | rust | 2.43× | 1.94–2.62× | 0.979 | faster |
| ztf_epoch_join | 2,171,251 | rust | 18.87× | 16.26–21.49× | 1.037 | faster |
| ztf_epoch_join_io | 2,171,251 | rust | 1.87× | 1.54–1.98× | 0.992 | faster |

### Named algorithm controls

These ratios compare Rastropy with the named NumPy or existing Astropy FFT alternative, rather than attributing the public Astropy speedup to Rust alone. Intervals describe paired comparisons; there is no separate control/control noise screen or performance verdict for these alternatives.

| Workflow | Elements | Named control | Control median | Control speedup vs Astropy | Rastropy speedup vs named control | Paired 95% interval | Parity |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| ztf_object_join | 131,072 | numpy_records_searchsorted | 2.474989s | 0.38× | 96.60× | 73.55–106.95× | passed_on_benchmark_input |
| ztf_object_join_io | 131,072 | numpy_records_searchsorted | 3.077644s | 0.55× | 4.38× | 4.11–4.77× | passed_on_benchmark_input |
| ztf_epoch_join | 2,171,251 | numpy_structured_rank_quicksort | 17.905881s | 0.86× | 21.84× | 20.32–26.84× | passed_on_benchmark_input |
| ztf_epoch_join_io | 2,171,251 | numpy_structured_rank_quicksort | 31.174094s | 0.89× | 2.10× | 1.57–2.21× | passed_on_benchmark_input |

descriptive paired comparison; no separate control/control noise screen

Accelerator routes in this **selected, unweighted corpus**:

- catalog: 4/4 cases use Rust (including mixed routes).

These counts are not astronomer-population coverage or speedup claims.

## Observed_super

Raw results (archive file `observed_super.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| ztf_object_join | 899,259 | rust | 20.24× | 18.78–21.79× | 1.038 | faster |
| ztf_object_join_io | 899,259 | rust | 2.32× | 2.06–2.57× | 1.050 | inconclusive |
| ztf_epoch_join | — | skipped | — | — | — | — |
| ztf_epoch_join_io | — | skipped | — | — | — | — |

### Named algorithm controls

These ratios compare Rastropy with the named NumPy or existing Astropy FFT alternative, rather than attributing the public Astropy speedup to Rust alone. Intervals describe paired comparisons; there is no separate control/control noise screen or performance verdict for these alternatives.

| Workflow | Elements | Named control | Control median | Control speedup vs Astropy | Rastropy speedup vs named control | Paired 95% interval | Parity |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| ztf_object_join | 899,259 | numpy_records_searchsorted | 21.319348s | 0.38× | 52.76× | 49.92–57.11× | passed_on_benchmark_input |
| ztf_object_join_io | 899,259 | numpy_records_searchsorted | 23.626405s | 0.52× | 4.45× | 4.13–4.80× | passed_on_benchmark_input |

descriptive paired comparison; no separate control/control noise screen

Accelerator routes in this **selected, unweighted corpus**:

- catalog: 2/2 cases use Rust (including mixed routes).

These counts are not astronomer-population coverage or speedup claims.

## Synthetic_large

Raw results (archive file `synthetic_large.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| table_join_multi | 1,000,000 | rust | 16.25× | 15.46–22.47× | 0.981 | faster |
| table_join_multi_u64 | 1,000,000 | rust | 16.65× | 11.44–19.63× | 1.064 | inconclusive |
| table_join_multi_eight | 1,000,000 | rust | 6.11× | 5.58–7.12× | 0.991 | faster |
| table_join_multi_named | 1,000,000 | rust | 16.83× | 16.33–18.99× | 0.968 | faster |
| table_join_multi_named_u64 | 1,000,000 | rust | 15.63× | 11.00–17.77× | 1.044 | faster |
| table_join_linear | 2,000,000 | rust | 8.75× | 7.97–9.40× | 0.989 | faster |
| table_join_linear_named_u64 | 2,000,000 | rust | 8.08× | 7.66–9.14× | 0.951 | faster |

### Named algorithm controls

These ratios compare Rastropy with the named NumPy or existing Astropy FFT alternative, rather than attributing the public Astropy speedup to Rust alone. Intervals describe paired comparisons; there is no separate control/control noise screen or performance verdict for these alternatives.

| Workflow | Elements | Named control | Control median | Control speedup vs Astropy | Rastropy speedup vs named control | Paired 95% interval | Parity |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| table_join_multi | 1,000,000 | numpy_records_searchsorted | 41.817605s | 0.38× | 42.72× | 38.50–45.93× | passed_on_benchmark_input |
| table_join_multi_u64 | 1,000,000 | numpy_records_searchsorted | 53.444953s | 0.32× | 52.19× | 37.37–55.05× | passed_on_benchmark_input |
| table_join_multi_eight | 1,000,000 | numpy_records_searchsorted | 56.482821s | 0.40× | 15.39× | 14.53–17.31× | passed_on_benchmark_input |
| table_join_multi_named | 1,000,000 | numpy_records_searchsorted | 40.017818s | 0.40× | 42.43× | 40.35–46.01× | passed_on_benchmark_input |
| table_join_multi_named_u64 | 1,000,000 | numpy_records_searchsorted | 49.782732s | 0.31× | 50.36× | 36.03–53.24× | passed_on_benchmark_input |
| table_join_linear | 2,000,000 | numpy_structured_rank_quicksort | 20.929507s | 0.76× | 11.47× | 10.77–11.56× | passed_on_benchmark_input |
| table_join_linear_named_u64 | 2,000,000 | numpy_structured_rank_quicksort | 22.150096s | 0.79× | 10.21× | 10.17–11.22× | passed_on_benchmark_input |

descriptive paired comparison; no separate control/control noise screen

Accelerator routes in this **selected, unweighted corpus**:

- catalog: 7/7 cases use Rust (including mixed routes).

These counts are not astronomer-population coverage or speedup claims.

## Synthetic_medium

Raw results (archive file `synthetic_medium.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| table_join_multi | 100,000 | rust | 32.85× | 28.53–38.20× | 0.988 | faster |
| table_join_multi_u64 | 100,000 | rust | 30.28× | 25.61–30.28× | 1.073 | inconclusive |
| table_join_multi_eight | 100,000 | rust | 18.60× | 15.40–20.98× | 0.956 | faster |
| table_join_multi_named | 100,000 | rust | 27.33× | 26.53–30.70× | 1.016 | faster |
| table_join_multi_named_u64 | 100,000 | rust | 24.08× | 17.99–32.33× | 1.092 | inconclusive |
| table_join_linear | 200,000 | rust | 17.87× | 9.58–24.24× | 1.384 | inconclusive |
| table_join_linear_named_u64 | 200,000 | rust | 17.09× | 12.71–22.28× | 1.227 | inconclusive |

### Named algorithm controls

These ratios compare Rastropy with the named NumPy or existing Astropy FFT alternative, rather than attributing the public Astropy speedup to Rust alone. Intervals describe paired comparisons; there is no separate control/control noise screen or performance verdict for these alternatives.

| Workflow | Elements | Named control | Control median | Control speedup vs Astropy | Rastropy speedup vs named control | Paired 95% interval | Parity |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| table_join_multi | 100,000 | numpy_records_searchsorted | 3.364539s | 0.38× | 87.53× | 76.01–102.37× | passed_on_benchmark_input |
| table_join_multi_u64 | 100,000 | numpy_records_searchsorted | 4.396862s | 0.30× | 100.26× | 86.76–102.66× | passed_on_benchmark_input |
| table_join_multi_eight | 100,000 | numpy_records_searchsorted | 5.106872s | 0.38× | 48.67× | 44.64–55.50× | passed_on_benchmark_input |
| table_join_multi_named | 100,000 | numpy_records_searchsorted | 3.340201s | 0.37× | 73.38× | 70.80–74.81× | passed_on_benchmark_input |
| table_join_multi_named_u64 | 100,000 | numpy_records_searchsorted | 4.279229s | 0.35× | 68.33× | 43.50–100.93× | passed_on_benchmark_input |
| table_join_linear | 200,000 | numpy_structured_rank_quicksort | 2.500168s | 0.91× | 19.64× | 10.53–28.17× | passed_on_benchmark_input |
| table_join_linear_named_u64 | 200,000 | numpy_structured_rank_quicksort | 2.183050s | 0.87× | 19.59× | 16.93–21.79× | passed_on_benchmark_input |

descriptive paired comparison; no separate control/control noise screen

Accelerator routes in this **selected, unweighted corpus**:

- catalog: 7/7 cases use Rust (including mixed routes).

These counts are not astronomer-population coverage or speedup claims.

## Synthetic_super

Raw results (archive file `synthetic_super.json`)

Source digest: `366d7ad397ce5bf74bbafc2f86cb86be638811f2bbf0f806e8e6795740509d33`.
Indexed revision **guarded-catalog-joins**: source.tar.gz (archive file `source.tar.gz`).
Source index (archive file `source-index.json`). Links match report filename and recorded source digest; the renderer does not validate archive contents.

| Workflow | Elements | Backend | Median speedup | Bootstrap 95% interval | A/A ratio | Verdict |
| --- | ---: | --- | ---: | --- | ---: | --- |
| table_join_multi | — | skipped | — | — | — | — |
| table_join_multi_u64 | — | skipped | — | — | — | — |
| table_join_multi_eight | — | skipped | — | — | — | — |
| table_join_multi_named | — | skipped | — | — | — | — |
| table_join_multi_named_u64 | — | skipped | — | — | — | — |
| table_join_linear | — | skipped | — | — | — | — |
| table_join_linear_named_u64 | — | skipped | — | — | — | — |

## Limits

All results are empirical. Five samples and a bootstrap interval do not establish cross-machine performance. High-redshift and delegated namespace controls are expected to remain near parity. Only the cases and sizes in the linked raw reports were measured; omitted workloads are not measured results. RSS includes imports and data setup; see the methodology for interpretation. The full 100× / 90% target is not established.
