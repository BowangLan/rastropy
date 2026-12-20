# FITS keyword and header readers on three Python versions

The [keyword](../development369/README.md) and
[editable header](../development370/README.md) comparisons were measured
on CPython 3.12. The paths also pass the behavioral checks below on
3.11 and 3.13. **We have no timing estimate for those two builds here.**
Use the [script launcher](../../scripts.md#read-an-exposure-list-from-fits-headers)
to check dispatch on your machine.

| Standard CPython | NumPy | Astropy | Keyword reader | Editable header reader |
|---|---|---|---|---|
| 3.11.18 | 2.4.6 | 7.2.4 | Default and fixed archive | Primary and extension 1 |
| 3.12.16 | 2.5.5 | 7.2.4 | Default and fixed archive | Primary and extension 1 |
| 3.13.18 | 2.5.5 | 7.2.4 | Default and fixed archive | Primary and extension 1 |

The [shared checks](../../../src/rastropy/_fits_getval.py) use
the CPython minor version and the exact NumPy and Astropy versions
in this table. They assume little-endian Linux and a conventional
interpreter with a GIL. Tests used x86-64 with the listed patch releases.
Other patch releases in the same minor series are an extrapolation.
The code checks source digests and selected live bindings. Changing
the NumPy pairing, using a free-threaded build, or missing a source file
leaves the original functions in place. The general `accelerate_fits()`
image parser retains its own qualification rules.

## What the tests cover

The same Rust functions operate on immutable bytes on all three builds.
They never see pointers to NumPy array storage. Astropy still parses
lazy values and provides the `Card` and `Header` types. We retain the
[keyword proof obligations](../development369/PROOF.md) and the
[header proof obligations](../development370/PROOF.md). These include
the precondition on fixed archive contents and permissions, and the
limited local file and header grammar. Portability across interpreters
is an empirical result. The integer arithmetic checks cover only the
modeled bounds and invariants.

* The [keyword screen](../development369/screen.py) tried 70,756 byte
  positions and values. The native classifier admitted 30,255. The
  [header screen](../development370/screen.py) tried 51,794 and admitted
  9,163. The comparisons check the admitted cases. A refusal by the
  classifier gives no evidence about equivalence for the declined input.
* All 102 primary and first-extension requests on the 51 FITS files
  shipped in Astropy matched. There were 31 Rust paths and 71 fallbacks,
  including 19 exceptions and four warnings.
* For [the keyword suites](../development369/upstream.py) the original,
  default and fixed contexts each passed 519 installed Astropy tests,
  with five skips and one deselection. **All 16 recorded calls delegated
  to Astropy** in each active context. The [header suites](../development370/upstream.py)
  each passed 933 tests with 16 skips and three deselections. The scope
  recorded six Rust reads and 28 fallbacks. The suites overlap. We compare
  the sorted test outcomes and keep coverage of the native path separate.
* The [JWST field checks](../development369/field_check.py) exercised
  2,745 present and 15 missing keywords under each policy. The
  [29-file checks](../development370/field_check.py) compared all 58
  primary and first-extension headers, before and after edits, with
  independent copies and the same eight Hubble observations and 409
  survey columns. The older card scanner does no work on Python 3.11 or
  3.13. Its presence in a context manager alone cannot decide which
  parser is active. The first-import test now checks the live binding.

## Repeat the checks

From a checkout with uv and Rust, run each command from the same shell.

```bash
for version in 3.11 3.12 3.13; do
    export UV_PROJECT_ENVIRONMENT="$PWD/.venv-$version"
    uv sync --locked --python "$version" --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
    uv run --locked --no-sync python -m pytest -q tests/test_fits_getval.py \
        tests/test_fits_getheader.py tests/test_fits_exposure_inventory.py \
        tests/test_jwst_exposure_groups.py
    bash docs/benchmarks/development371/check.sh
done
unset UV_PROJECT_ENVIRONMENT
```

The installed suites need no external data. For the field checks, first
follow [the JWST download](../development369/METHOD.md#reproduce) and
[the four-source download](../development370/PROOF.md) to stage the
files. The JWST directory must contain the 15 rate files alone. To avoid
copying, link the 15 specified files from the larger directory. Run both
field checks with the desired interpreter.

```bash
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B docs/benchmarks/development369/field_check.py "$JWST_RATES"
uv run --locked --no-sync python -B docs/benchmarks/development370/field_check.py "$FITS_METADATA"
```
