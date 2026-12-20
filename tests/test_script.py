"""Run the same source with the interpreter and with explicit scopes."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.io import fits

import rastropy
from rastropy import __main__ as launcher
from rastropy.__main__ import SCOPES, _arguments

ROOT = Path(__file__).resolve().parents[1]
CLI = ("-m", "rastropy")


def python(directory, *args, disable=False):
    env = os.environ.copy()
    env.pop("RASTROPY_DISABLE_ACCELERATION", None)
    env.pop("PYTHONSAFEPATH", None)
    if disable:
        env["RASTROPY_DISABLE_ACCELERATION"] = "1"
    env["PYTHONPATH"] = str(Path(rastropy.__file__).resolve().parents[1])
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return subprocess.run(
        [sys.executable, "-B", *args], cwd=directory, env=env, capture_output=True, timeout=120
    )


def test_script_identity_arguments_and_exit(tmp_path):
    folder = tmp_path / "observing run"
    folder.mkdir()
    (folder / "catalog.py").write_text("name = 'catalog'\n")
    script = folder / "stars.py"
    script.write_bytes(
        b"""# coding: latin-1
import atexit, catalog, os, sys
print('\xe9', catalog.name, os.getcwd(), sys.argv, sys.path[0])
print(__name__, __loader__.name, __package__, __spec__, __file__, __cached__)
print(__builtins__.__name__, sorted(k for k in globals() if not k.startswith('_')))
def done():
    import __main__
    print(__main__.__dict__ is globals(), sys.argv)
atexit.register(done)
raise SystemExit(19)
"""
    )
    args = ("./observing run/stars.py", "--", "--help", "a b", "--scope", "--audit", "")
    baseline = python(tmp_path, *args)
    result = python(tmp_path, *CLI, "--scope", "polynomial-fits", *args)
    assert result.returncode == baseline.returncode == 19, result.stderr
    assert result.stdout == baseline.stdout and b"True" in baseline.stdout
    assert result.stderr == baseline.stderr == b""


@pytest.mark.parametrize(
    "argv,problem",
    [
        ([], "required"),
        (["--scope", "tables"], "missing Python file"),
        (["--scope", "astropy.io", "stars.py"], "unknown scope"),
        (["--scope", "tables", "--scope", "tables-aggregate", "stars.py"], "repeated scope"),
        (["--scope", "quantities", "--scope", "quantities-scalars", "x.py"], "repeated scope"),
        (["--scope", "quantities", "."], "regular file"),
        (["--scope", "tables", "absent.py"], "regular file"),
    ],
)
def test_reject_invalid_launch(argv, problem, capsys):
    with pytest.raises(SystemExit) as error:
        _arguments(argv)
    assert error.value.code == 2 and problem in capsys.readouterr().err


def test_all_public_scope_names_and_double_dash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("-source.py").touch()
    for scope, (factory, _) in SCOPES.items():
        assert factory in rastropy.__all__ and callable(getattr(rastropy, factory))
        args = _arguments(["--scope", scope, "--", "-source.py", "--", "-4"])
        assert args.scope == [scope] and args.script == ["-source.py", "--", "-4"]


@pytest.mark.parametrize("entry_error", [False, True])
def test_scope_composition_and_partial_entry(tmp_path, monkeypatch, entry_error):
    script = tmp_path / "target.py"
    script.touch()
    events = []

    @contextmanager
    def tables(*, aggregate):
        assert aggregate is True
        if not sys.flags.safe_path:
            assert sys.path[0] == str(script.resolve().parent)
        events.append("enter tables")
        try:
            yield
        finally:
            events.append("exit tables")

    @contextmanager
    def fits():
        events.append("enter fits")
        if entry_error:
            raise RuntimeError("unavailable")
        try:
            yield
        finally:
            events.append("exit fits")

    monkeypatch.setattr(rastropy, "accelerate_tables", tables)
    monkeypatch.setattr(rastropy, "accelerate_fits", fits)
    monkeypatch.setattr(launcher, "_script", events.append)
    argv = ["rastropy", "--scope", "tables-aggregate", "--scope", "fits", str(script)]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    if entry_error:
        with pytest.raises(RuntimeError, match="unavailable"):
            launcher.main()
        assert events == ["enter tables", "enter fits", "exit tables"]
    else:
        launcher.main()
        assert events == ["enter tables", "enter fits", [str(script)], "exit fits", "exit tables"]


def test_safe_path_does_not_insert_script_directory(tmp_path):
    source = tmp_path / "source.py"
    source.write_text(
        "import sys, pathlib\n"
        "assert sys.flags.safe_path\n"
        "assert str(pathlib.Path(__file__).parent) not in sys.path\n"
    )
    result = python(tmp_path, "-P", *CLI, "--scope", "polynomial-fits", source)
    assert result.returncode == 0, result.stderr


def test_program_error_and_cleanup(tmp_path):
    source = tmp_path / "bad.py"
    source.write_text(
        """import atexit
from astropy.modeling.fitting import _NonLinearLSQFitter as base
from astropy.table import Table
@atexit.register
def after():
    print(base._wrap_deriv.__code__.co_filename.endswith('astropy/modeling/fitting.py'))
    print(Table.group_by.__code__.co_filename.endswith('astropy/table/table.py'))
raise ValueError("bad observation")
"""
    )
    args = ("--scope", "polynomial-fits", "--scope", "tables", "--audit")
    result = python(tmp_path, *CLI, *args, source)
    assert result.returncode == 1
    assert result.stdout == b"True\nTrue\n", result.stderr
    assert result.stderr.endswith(b"ValueError: bad observation\n")
    assert json.loads(result.stderr.splitlines()[0]) == {"rastropy_dispatch": []}


def test_bootstrap_sdss_script_from_outside_checkout(tmp_path):
    from astropy.table import Table

    z = np.linspace(2.25, 2.274, 16)
    Table(
        {
            "Z_VI": z,
            "Z_PIPE": z + 0.001 * np.cos(80 * z),
            "CLASS_PERSON": np.full(16, 3),
            "Z_CONF_PERSON": np.full(16, 3),
            "ZWARNING": np.zeros(16, dtype=int),
        }
    ).write(tmp_path / "catalog.fits")
    args = (ROOT / "examples/sdss_bootstrap.py", "catalog.fits")
    ref = python(tmp_path, *args, "stock.ecsv", "--tier", "medium")
    assert ref.returncode == 0, ref.stderr
    run = python(
        tmp_path, *CLI, "--scope", "bootstrap", "--audit", *args, "fast.ecsv", "--tier", "medium"
    )
    assert run.returncode == 0, run.stderr
    assert (tmp_path / "fast.ecsv").read_bytes() == (tmp_path / "stock.ecsv").read_bytes()
    (event,) = json.loads(run.stderr)["rastropy_dispatch"]
    assert event["operation"] == "stats.bootstrap" and event["calls"] == 1


def test_weighted_sdss_example(tmp_path):
    wave = np.linspace(3.58, 3.96, 1024)
    flux = 1.0 - 0.1 * np.sin(20.0 * wave)
    ivar = np.linspace(0.8, 1.2, len(flux))
    flux[12] = np.nan
    ivar[:2] = [0, -1]
    ivar[2] = np.inf
    columns = [
        fits.Column(name=k, format="E", array=v)
        for k, v in (("flux", flux), ("ivar", ivar), ("loglam", wave))
    ]
    fits.BinTableHDU.from_columns(columns, name="COADD").writeto(tmp_path / "spectrum.fits")
    args = (ROOT / "examples/sdss_trend.py", "spectrum.fits", "--output")
    baseline = python(tmp_path, *args, "stock.npy")
    assert baseline.returncode == 0, baseline.stderr
    residual = np.load(tmp_path / "stock.npy", allow_pickle=False)
    assert np.flatnonzero(np.isnan(residual)).tolist() == [0, 1, 2, 12]
    for disabled in (False, True):
        output = tmp_path / f"out-{disabled}.npy"
        run = python(
            tmp_path, *CLI, "--audit", "--scope", "polynomial-fits", *args, output, disable=disabled
        )
        assert run.returncode == 0, run.stderr
        assert run.stdout == baseline.stdout and run.stderr.startswith(baseline.stderr)
        assert output.read_bytes() == (tmp_path / "stock.npy").read_bytes()
        calls = json.loads(run.stderr[len(baseline.stderr) :])["rastropy_dispatch"]
        native = [c for c in calls if c["backend"] == "rust"]
        if disabled or astropy.__version__ != "7.2.4" or np.__version__ != "2.5.5":
            assert not native
        else:
            (call,) = native
            assert call["operation"] == "modeling.polynomial_fit" and call["calls"] > 0


@pytest.mark.parametrize("scales", [False, True])
def test_chain_script_readback_and_dispatch(tmp_path, scales):
    from astropy import units as u
    from astropy.table import QTable

    # Reordered fields, an unused column, a repeated sample and an excluded row.
    path = tmp_path / "chain.1.txt"
    path.write_text("# H0 ignored omegam weight\n69 1 .31 2\n71 2 .27 1\n69 3 .31 4\n65 4 .32 3\n")
    extra = ["--include-scales"] if scales else []
    scopes = ["--scope", "hubble-scales"] if scales else []
    args = (ROOT / "examples/desi_models.py", path, *extra, "--rows", "3", "--output")
    stock = python(tmp_path, *args, "stock.ecsv")
    scoped = python(tmp_path, *CLI, "--scope", "flat-models", *scopes, "--audit", *args, "out.ecsv")
    assert stock.returncode == 0, stock.stderr
    assert scoped.returncode == 0, scoped.stderr
    assert stock.stdout == scoped.stdout and scoped.stderr.startswith(stock.stderr)
    result = tmp_path / "out.ecsv"
    assert result.read_bytes() == (tmp_path / "stock.ecsv").read_bytes()
    table = QTable.read(result, format="ascii.ecsv")
    assert table.meta == dict(redshift=0.5, model="FlatLambdaCDM", Tcmb0_K=0.0)
    assert table["weight"].tolist() == [2, 1, 4]
    assert table["angular_diameter_distance"].unit == u.Mpc
    assert table["matter_density0"].unit == u.g / u.cm**3
    assert len(table.colnames) == (9 if scales else 6)
    if scales:
        assert table["h"].tolist() == [0.69, 0.71, 0.69]
        assert table["hubble_distance"].unit == u.Mpc
        assert table["hubble_time"].unit == u.Gyr
    critical = table["critical_density0"]
    assert critical[0] == critical[2] < critical[1]
    assert np.all(table["matter_density0"] == critical * table["omegam"])
    calls = json.loads(scoped.stderr[len(stock.stderr) :])["rastropy_dispatch"]
    if astropy.__version__ == "7.2.4" and np.__version__ in ("2.4.6", "2.5.5"):
        operations = {"cosmology.FlatLambdaCDM.__init__"}
        if scales:
            operations.update(
                "cosmology.FLRW." + k for k in ("h", "hubble_distance", "hubble_time")
            )
        assert {(r["operation"], r["backend"]): r["calls"] for r in calls} == {
            (op, backend): count
            for op in operations
            for backend, count in (("astropy", 1), ("rust", 2))
        }


@pytest.mark.parametrize("disabled", [False, True])
def test_quantities_scalars_script(tmp_path, disabled):
    from rastropy import _quantity_scalar

    script = tmp_path / "separation.py"
    script.write_text(
        "from astropy import units as u\n"
        "print([u.Quantity(v, u.deg).to_value(u.arcmin) for v in (0.5, 2.5)])\n"
        "print(u.Quantity(8.5, 'kpc'))\n"
    )
    baseline = python(tmp_path, script)
    actual = python(
        tmp_path, *CLI, "--scope", "quantities-scalars", "--audit", script, disable=disabled
    )
    assert baseline.returncode == actual.returncode == 0, actual.stderr
    assert baseline.stdout == actual.stdout and baseline.stderr == b""
    events = json.loads(actual.stderr)["rastropy_dispatch"]
    expected = []
    if not disabled and _quantity_scalar._SUPPORTED:
        expected = [
            dict(operation="Quantity.__new__", backend="rust", reason=reason, calls=n)
            for reason, n in (("scalar", 2), ("scalar unit name", 1))
        ]
    assert events == expected


def test_metadata_copy_script_keeps_original_classes_and_restores(tmp_path):
    from rastropy import _metadata_copy

    source = tmp_path / "spectrum.py"
    source.write_text(
        """import atexit
import copy
from astropy.table import Table, table
@atexit.register
def after():
    print(table.deepcopy is copy.deepcopy)
t = Table({"counts": [1, 2]})
ids = list(range(4096))
t.meta = {"events": ids, "same": ids}
u = t.copy()
assert type(u) is Table and type(u) is type(t)
assert u.meta["events"] is u.meta["same"]
u.meta["events"].clear()
u["counts"][0] = 0
print(len(ids), t["counts"][0])
"""
    )
    reference = python(tmp_path, source)
    assert reference.returncode == 0 and not reference.stderr
    assert reference.stdout == b"4096 1\nTrue\n"
    for disabled in (False, True):
        run = python(
            tmp_path, *CLI, "--scope", "metadata-copies", "--audit", source, disable=disabled
        )
        assert run.returncode == 0 and run.stdout == reference.stdout, run.stderr
        (call,) = json.loads(run.stderr)["rastropy_dispatch"]
        assert call["operation"] == "metadata.deepcopy" and call["calls"] == 1
        native = _metadata_copy._SUPPORTED and not disabled
        assert call["backend"] == ("rust" if native else "astropy")


@pytest.mark.parametrize(
    "scope,side,expected",
    [
        ("reuse-pixel-mappings", 128, {"repeated mapping": 2}),
        ("pixel-mappings", 256, {"tiled mapping": 4}),
        ("reproject-mappings", 257, {"tiled mapping": 2, "repeated mapping": 2}),
    ],
)
def test_registration_updates_science_data_and_geometry(tmp_path, scope, side, expected):
    from astropy.wcs import WCS

    if scope == "reproject-mappings":
        pytest.importorskip("reproject")
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [275.19583333, -16.17166667]
    w.wcs.crpix = [64, 64]
    w.wcs.cdelt = [-1 / 3600, 1 / 3600]
    y, x = np.indices((side, side), dtype=float)
    data = 7 * y + x
    inputs = []
    for index, (dx, factor) in enumerate([(0, 1), (0, 2), (3, 1), (0, 4)]):
        path = tmp_path / f"exp{index}.fits"
        w.wcs.crpix[0] = 64 + dx
        header = w.to_header()
        header["BUNIT"] = "MJy/sr"
        fits.writeto(path, factor * data, header)
        inputs.append(path)
    script = ROOT / "examples/register_images.py"
    reference = tmp_path / "stock.fits"
    result = tmp_path / "registered.fits"
    stock = python(tmp_path, script, inputs[0], reference, *inputs)
    assert stock.returncode == 0, stock.stderr
    run = python(
        tmp_path,
        *CLI,
        "--scope",
        scope,
        "--audit",
        script,
        inputs[0],
        result,
        *inputs,
    )
    assert run.returncode == 0, run.stderr
    assert result.read_bytes() == reference.read_bytes()
    with fits.open(result) as stack:
        assert len(stack) == 5
        a, b, c, d = [stack["SCI", i] for i in range(1, 5)]
        assert all(hdu.header["BUNIT"] == "MJy/sr" for hdu in stack[1:])
        assert np.array_equal(b.data, a.data * 2, equal_nan=True)
        assert np.array_equal(d.data, a.data * 4, equal_nan=True)
        np.testing.assert_allclose(c.data[8:-8, 8:-8], data[8:-8, 11:-5], atol=1e-7, rtol=0)
    calls = json.loads(run.stderr)["rastropy_dispatch"]
    assert len(calls) == len(expected)
    assert all(c["operation"] == "wcs.pixel_to_pixel" and c["backend"] == "rust" for c in calls)
    assert {c["reason"]: c["calls"] for c in calls} == expected


def test_reproject_bounded_cli(tmp_path):
    pytest.importorskip("reproject")
    source = ROOT / "examples/reproject_field.py"
    stock = python(tmp_path, source)
    assert stock.returncode == 0 and not stock.stderr, stock.stderr
    first, second = stock.stdout.splitlines()
    assert first.split()[0] == second.split()[0] and first != second
    for disable in (False, True):
        run = python(
            tmp_path, *CLI, "--scope", "reproject-bounded", "--audit", source, disable=disable
        )
        assert run.returncode == 0 and run.stdout == stock.stdout, run.stderr
        calls = json.loads(run.stderr)["rastropy_dispatch"]
        hits = {c["reason"]: c["calls"] for c in calls if c["backend"] == "rust"}
        if disable:
            assert not hits
        else:
            assert hits == {
                "bilinear": 2,
                "tiled mapping": 1,
                "bounded roundtrip": 1,
                "repeated mapping": 1,
            }


def test_audit_file_preserves_stderr_and_reserves_destination(tmp_path):
    script = tmp_path / "science.py"
    script.write_text(
        "from pathlib import Path\n"
        "import os, sys\n"
        "Path('ran').touch()\n"
        "print('observer message', file=sys.stderr)\n"
        "os.chdir('..')\n"
        "raise SystemExit(12)\n"
    )
    command = (*CLI, "--scope", "tables", "--audit-file", "calls.json", "science.py")
    result = python(tmp_path, *command)
    assert result.returncode == 12 and result.stderr == b"observer message\n"
    file = tmp_path / "calls.json"
    assert json.loads(file.read_text()) == {"rastropy_dispatch": []}
    (tmp_path / "ran").unlink()
    result = python(tmp_path, *command)
    assert result.returncode != 0 and b"FileExistsError" in result.stderr
    assert not (tmp_path / "ran").exists()
    assert json.loads(file.read_text()) == {"rastropy_dispatch": []}
    result = python(tmp_path, *CLI, "--audit", *command[2:])
    assert result.returncode == 2 and b"not allowed" in result.stderr


@pytest.mark.parametrize("disable", [False, True])
@pytest.mark.parametrize("file", [False, True])
def test_explain_audits_scope_entry_and_preserves_exit(tmp_path, disable, file):
    (tmp_path / "run.py").write_text(
        "from astropy.stats import bayesian_blocks\n"
        "import numpy as np\n"
        "print(bayesian_blocks(np.arange(10.0)).tolist())\n"
        "raise SystemExit(17)\n"
    )
    args = ["--scope", "bayesian-blocks", "--explain"]
    if file:
        args.extend(["--audit-file", "calls.json"])
    result = python(tmp_path, *CLI, *args, "run.py", disable=disable)
    assert result.returncode == 17 and result.stdout == b"[0.0, 9.0]\n"
    if file:
        assert result.stderr == b""
    data = (tmp_path / "calls.json").read_bytes() if file else result.stderr
    (call,) = json.loads(data)["rastropy_dispatch"]
    assert call["calls"] == 1
    if disable:
        assert call["operation"] == "accelerate_bayesian_blocks"
        assert call["backend"] == "inactive"
        assert call["reason"].startswith("acceleration disabled")
    else:
        assert call["operation"] == "stats.bayesian_blocks"
        assert call["backend"] == "astropy"
        assert call["reason"].startswith("event fitness requires")
