# Unreleased deep-import routing candidate

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

This is an isolated overlay on the frozen Rastropy 0.6 implementation, not a
published release. The measured checkout and its benchmark source identity are
unchanged. No Rust build, environment installation or performance measurement
was made for this candidate. `baseline.json` identifies the measured source and
the byte-identical native extension used by the small tests.

Ten local source modules expose the existing public hybrid objects through
canonical deep imports:

| Namespace | Local modules | Accelerated public bindings |
|---|---|---|
| statistics | `sigma_clipping`, `funcs`, `biweight`, `histogram` | clipping functions, MAD, three biweight functions, histogram/bin edges |
| time | `core` | `Time` |
| coordinates | `sky_coordinate` | `SkyCoord` |
| tables | `table`, `operations` | `Table`, `QTable`, `join`, `unique` |
| WCS | `wcs` | `WCS` |
| convolution | `convolve` | `convolve`; the original `convolve_fft` is retained |

Other names forward to the original Astropy objects. The helper in `_compat.py`
preloads real local modules, verifies their origin before updating bindings,
and refreshes their exports after parent reloads. Callable/module name
collisions for histogram and convolution retain the public callable. Importing
these shims does not execute a second copy of Astropy source or replace its
modules, classes, formats, frames or registries.

The candidate also fixes a preexisting malformed-call convolution gap: invalid
argument binding reaches Astropy's decorated entry point so its exception type
and message are preserved. Valid NDData inputs retain the original fallback.
The additional Python binding cost is unmeasured.

## Limits

- Local modules have different object, file and module metadata identities from
  Astropy aliases. `table.table` and `convolution.convolve` synthesize an explicit
  `__all__` from the original public namespace, which is an added attribute.
- Existing local container/Time/WCS/SkyCoord and private format class identity,
  allocation, serialization and canonical YAML/ECSV restoration gaps remain.
  Original Astropy objects restored by serializers do not become local classes.
- Module-global rebinding is not transparent. Assigning a helper on a local
  forwarding module does not change the globals of an original Astropy
  function. The retained review includes a concrete histogram monkeypatch
  difference. No automatic writes are propagated into Astropy.
- An unchanged downstream dependency still imports `astropy`. Caller-only
  import rewriting does not redirect its own module-bound or deep imports.
  These tests make no claim that any complete dependent-project recipe ran.
- No new scientific input domain is admitted. Passing import checks and bounded
  numerical examples is empirical evidence, not API-domain equivalence or a
  100×/90% result.

## Reproduction

The archive excludes the binary. Attach the already-validated 0.6 CPython 3.12
Linux wheel's extension using `attach_native.py --wheel /path/to/wheel.whl`.
It checks the full extension hash and never overwrites a different file. Use
the existing uv-locked project environment, set `PYTHONPATH` to this candidate's
`src`, and run its focused tests from this directory with one BLAS/OpenMP
thread. Every test family checks the actual candidate/native origin. No
installation of this overlay is needed.

The final joint run passed **78 focused tests**, with no failures or skips.
Validation details, exact source/native hashes, raw JUnit result and review
reproductions accompany the archive. This result covers the isolated candidate
after the route/reload fixes. It is separate from the published 0.6 test run.
