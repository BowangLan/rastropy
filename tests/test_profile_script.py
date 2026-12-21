"""End-to-end script profiling, scope selection and repeatability checks."""

import cProfile
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import astropy
import numpy as np
import pytest

import rastropy
from rastropy import _benchmark_report as reports
from rastropy import _native, _probe
from rastropy import _profile as profile
from rastropy.__main__ import SCOPES

BLOCKS = """
import numpy as np
from astropy.stats import bayesian_blocks as make_bins
t = np.arange(40.)
print(make_bins(t, np.cos(t), 0.1, fitness="measures").size)
print(make_bins(t[:10]).size)
"""


def run(tmp_path, *argv, disable=False):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(rastropy.__file__).resolve().parents[1])
    env.pop("PYTHONSAFEPATH", None)
    env.pop("RASTROPY_DISABLE_ACCELERATION", None)
    if disable:
        env["RASTROPY_DISABLE_ACCELERATION"] = "true"
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return subprocess.run(
        [sys.executable, "-B", "-m", "rastropy", *argv],
        env=env,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=240,
    )


def test_scope_names_and_runtime(monkeypatch):
    assert set(profile._SCOPES.values()) <= SCOPES.keys()
    before = dict(np.geterr())
    with np.errstate(over="raise"):
        issues = profile._environment()["issues"]
        assert issues["bayesian-blocks"].startswith("requires the default NumPy")
        assert issues["transit-search"] is None
    assert np.geterr() == before
    monkeypatch.setattr(astropy, "__version__", "7.2.99")
    required = "8.0.3" if rastropy.__version__.endswith("+astropy8") else "7.2.4"
    assert set(profile._environment()["issues"].values()) == {f"requires Astropy {required}"}


@pytest.mark.parametrize("disable", [False, True])
def test_doctor(tmp_path, disable):
    result = run(tmp_path, "doctor", "--json", disable=disable)
    assert result.returncode == 0 and not result.stderr
    data = json.loads(result.stdout)
    assert "probes" not in data
    assert str(tmp_path) not in result.stdout and str(Path(_native.__file__)) not in result.stdout
    assert data["native_sha256"] == hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest()
    assert data["timeseries_reference"] == astropy.__version__
    assert data["edition"] == ("timeseries" if astropy.__version__ == "8.0.3" else "full")
    assert data["versions"]["astropy"] == astropy.__version__
    assert data["versions"]["numpy"] == np.__version__
    assert data["platform"]
    assert set(data["issues"]) == {"bayesian-blocks", "transit-search"}
    if disable:
        assert all(issue.startswith("acceleration disabled") for issue in data["issues"].values())
    else:
        assert all(issue is None for issue in data["issues"].values())


def test_digest_fails_closed_without_a_readable_binary(tmp_path):
    assert profile._native_digest(None) is None
    assert profile._native_digest(type("missing", (), {"__file__": tmp_path})) is None
    path = tmp_path / "lib.so"
    path.write_bytes(b"a" * 500_000)
    native = type("library", (), {"__file__": path})
    assert profile._native_digest(native) == hashlib.sha256(path.read_bytes()).hexdigest()
    path.write_bytes(b"different build")
    assert profile._native_digest(native) == hashlib.sha256(b"different build").hexdigest()


@pytest.mark.parametrize("disable", [False, True])
def test_doctor_verifies_real_calls_and_delegation(tmp_path, disable):
    result = run(tmp_path, "doctor", "--probe", "--json", disable=disable)
    assert result.returncode == (3 if disable else 0) and not result.stderr
    rows = json.loads(result.stdout)["probes"]
    assert len(rows) == 5 and all(r["matched"] and r["restored"] for r in rows)
    assert [r["name"] for r in rows] == [
        "measurements",
        "ten events",
        "likelihood",
        "weighted snr",
        "seven periods",
    ]
    assert [r["expected"] for r in rows] == ["rust", "astropy", "rust", "rust", "astropy"]
    if disable:
        assert {r["status"] for r in rows} == {"unavailable"}
        assert [r["backend"] for r in rows] == ["inactive"] * 2 + ["astropy"] * 3
        assert all(r["reason"].startswith("acceleration disabled") for r in rows)
    else:
        assert all(r["status"] == "passed" and r["expected"] == r["backend"] for r in rows)
        assert rows[1]["reason"].startswith("event fitness requires 32")
        assert rows[4]["reason"].startswith("BLS requires at least 8")
        assert all("matched" in line for line in list(_probe.lines(rows))[1:6])


def test_probe_preserves_callers_context_and_bindings():
    before = _probe._bindings()
    state = np.geterr()
    with rastropy.capture_dispatch(details=True) as outer:
        rows, code = _probe.run()
    assert code == 0 and all(r["restored"] and r["matched"] for r in rows)
    assert not outer and np.geterr() == state
    assert all(a is b for a, b in zip(before, _probe._bindings(), strict=True))


@pytest.mark.parametrize("failure", ["different", "exception", "warning", "unobserved", "extra"])
def test_probe_detects_failures_without_recording_private_values(monkeypatch, capsys, failure):
    import warnings

    check = _probe._evaluate
    visits = 0

    def altered(name, operation):
        nonlocal visits
        visits += 1
        if visits != 2:
            return check(name, operation)
        if failure == "unobserved":
            return first
        result = check(name, operation)
        if failure == "different":
            return b"secret"
        if failure == "exception":
            raise OSError("/private/secret")
        if failure == "warning":
            warnings.warn("secret", RuntimeWarning, stacklevel=1)
        if failure == "extra":
            check(name, operation)
        return result

    first = check("measurements", "stats.bayesian_blocks")
    monkeypatch.setattr(_probe, "_evaluate", altered)
    with pytest.raises(SystemExit) as exc:
        profile.main("doctor", ["--json", "--probe"])
    assert exc.value.code == 1
    output = capsys.readouterr().out
    assert "secret" not in output
    rows = json.loads(output)["probes"]
    assert rows[0]["status"] == "failed" and rows[0]["restored"]
    assert rows[0]["matched"] is (failure in ("extra", "unobserved"))
    assert all(r["status"] == "passed" for r in rows[1:])
    assert "Probe failed" in list(_probe.lines(rows))[-1]


def test_probe_stops_before_comparing_an_altered_binding(monkeypatch):
    snapshots = iter([_probe._bindings(), (None, None, None)])
    monkeypatch.setattr(_probe, "_bindings", lambda: next(snapshots))
    rows, status = _probe.run()
    assert status == 1 and len(rows) == 1
    assert rows[0]["matched"] and not rows[0]["restored"]


def test_profile_once_preserves_stdout_argv_path_and_exit(tmp_path):
    folder = tmp_path / "one run"
    folder.mkdir()
    (folder / "helper.py").write_text("name = 'catalog'\n")
    (folder / "source.py").write_text(
        "import sys, helper, __main__, os\n"
        "from pathlib import Path\n"
        "assert __main__.__dict__ is globals()\n"
        "assert __name__ == '__main__' and __loader__.name == '__main__'\n"
        "assert sys.argv == ['./one run/source.py','--','--scope','private arg', '']\n"
        "print(helper.name)\n"
        "with Path('visits').open('a') as out: out.write('one\\n')\n"
        + BLOCKS
        + "print('observer log', file=sys.stderr)\n"
        "os.chdir('..')\n"
        "raise SystemExit(19)\n"
    )
    args = ("./one run/source.py", "--", "--scope", "private arg", "")
    result = run(tmp_path, "profile", "--json", "once.json", *args)
    assert result.returncode == 19 and result.stderr == "observer log\n"
    assert result.stdout.startswith("catalog\n")
    assert (tmp_path / "visits").read_text() == "one\n"
    raw = (tmp_path / "once.json").read_text()
    assert "private arg" not in raw and "one run" not in raw and str(tmp_path) not in raw
    data = json.loads(raw)
    assert data["runtime"]["native_sha256"] == profile._native_digest(_native)
    assert "probes" not in data["runtime"]
    assert data["outcome"] == "exited early" and data["elapsed_ns"] > 0
    assert data["dispatch"] == [] and data["scopes"] == []
    assert profile._suggestions(data)[0] == "bayesian-blocks"
    matched = [op for op in data["operations"] if op["operation"] == "stats.bayesian_blocks"]
    assert len(matched) == 1 and matched[0]["calls"] == 2
    assert matched[0]["inclusive_ns"] >= matched[0]["self_ns"] > 0
    again = run(tmp_path, "profile", "--json", "once.json", *args)
    assert again.returncode == 2
    assert (tmp_path / "visits").read_text() == "one\n"
    assert (tmp_path / "once.json").read_text() == raw


def test_default_text_and_multiple_scopes(tmp_path):
    (tmp_path / "mix.py").write_text(
        BLOCKS + "from astropy.timeseries import BoxLeastSquares\n"
        "model = BoxLeastSquares(t, np.sin(t))\n"
        "model.power(np.linspace(1, 2, 7), .2)\n"
    )
    first = run(tmp_path, "profile", "mix.py")
    assert first.returncode == 0, first.stderr
    assert "one run" in first.stderr and "faster" not in first.stderr
    assert "stats.bayesian_blocks" in first.stderr and "--scope bayesian-blocks" in first.stderr
    assert "BoxLeastSquares.power" in first.stderr and "--scope transit-search" in first.stderr
    args = ["profile", "--scope", "bayesian-blocks", "--scope", "transit-search", "mix.py"]
    second = run(tmp_path, *args)
    assert second.returncode == 0 and second.stdout == first.stdout, second.stderr
    assert "rust  measures" in second.stderr
    assert "event fitness requires 32" in second.stderr
    assert "BLS requires at least 8 periods" in second.stderr
    disabled = run(tmp_path, *args, disable=True)
    assert disabled.returncode == 0 and disabled.stdout == first.stdout, disabled.stderr
    assert "inactive  acceleration disabled" in disabled.stderr
    assert "astropy  acceleration disabled" in disabled.stderr
    assert "rust  measures" not in disabled.stderr


def test_import_alone_and_similar_local_function_suggest_nothing(tmp_path):
    (tmp_path / "local.py").write_text(
        "import astropy.timeseries, astropy.stats\n"
        "def bayesian_blocks(t): return max(t)\n"
        "print(bayesian_blocks([1,2]))\n"
    )
    result = run(tmp_path, "profile", "--json", "data", "local.py")
    assert result.returncode == 0 and result.stdout == "2\n"
    assert json.loads((tmp_path / "data").read_text())["operations"] == []


def test_error_and_unobserved_route(tmp_path):
    (tmp_path / "crash.py").write_text(
        "from astropy.timeseries import BoxLeastSquares\n"
        "import numpy as np\n"
        "t = np.arange(64.)\n"
        "BoxLeastSquares(t, np.cos(t)).power([1.5, 2.5], 0.25, method='slow')\n"
        "raise RuntimeError('bad target')\n"
    )
    result = run(tmp_path, "profile", "--scope", "transit-search", "crash.py")
    assert result.returncode == 1
    assert "RuntimeError: bad target" in result.stderr
    assert "No decisions recorded" in result.stderr
    assert "BoxLeastSquares.power" in result.stderr and "failed" in result.stderr


@pytest.mark.parametrize(
    "args",
    [
        ["--scope", "missing"],
        ["--scope", "tables", "--scope", "tables-aggregate"],
        ["--json", "run", "--compare", "other"],
        ["--compare", "existing"],
        ["--compare", "new", "--rounds", "7"],
        ["--compare", "new", "--threads", "0"],
        ["--compare", "new", "--timeout", "0"],
        ["--timeout", "2"],
        ["--rounds", "6"],
        ["--threads", "2"],
        ["--json", "existing"],
    ],
)
def test_validate_before_script(args, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "existing").touch()
    (tmp_path / "work.py").write_text("raise AssertionError('ran early')\n")
    with pytest.raises(SystemExit) as err:
        profile.main("profile", [*args, "work.py"])
    assert err.value.code == 2


def test_choose_does_not_repeat_unknown_or_already_accelerated(capsys):
    data = {
        "runtime": profile._environment(),
        "operations": [],
        "dispatch": [],
        "scopes": [],
        "outcome": "completed",
        "elapsed_ns": 1200,
    }
    with pytest.raises(ValueError, match="no matching"):
        profile._choose(data, [])
    assert profile._choose(data, ["fits-open"]) == ["fits-open"]
    data["dispatch"] = [dict(operation="test", calls=1, backend="rust", reason="")]
    with pytest.raises(ValueError, match="already used"):
        profile._choose(data, ["tables"])
    assert "faster" not in capsys.readouterr().err


def test_profile_and_repeat_in_fresh_processes(tmp_path):
    script = tmp_path / "job with space.py"
    script.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "assert list(Path.cwd().iterdir()) == []\n"
        "assert sys.argv[1:] == ['--scope', 'other', 'private flag']\n"
        "with Path(__file__).with_suffix('.runs').open('a') as f: f.write('run\\n')\n"
        + BLOCKS
        + "Path('result').write_text('computed')\n"
    )
    out = tmp_path / "trial"
    result = run(tmp_path, "profile", "--compare", out, script, "--scope", "other", "private flag")
    assert result.returncode == 0, result.stderr
    assert script.with_suffix(".runs").read_text() == "run\n" * 22
    assert "22 script executions" in result.stderr
    assert "Comparing --scope bayesian-blocks" in result.stderr
    assert "Launch to exit · Astropy" in result.stdout and "Rastropy" in result.stdout
    assert "All checked outputs matched" in result.stdout
    assert "private flag" not in (out / "report.json").read_text()
    reports.verify(out)
    data = json.loads((out / "report.json").read_text())["measurements"]
    assert data["profile"]["scopes"] == [] and data["profile"]["dispatch"] == []
    assert data["profile_output"] == reports.fingerprint(data["observed"])
    assert data["scopes"] == ["bayesian-blocks"]
    assert len(data["visits"]) == 7
    assert reports.summarize(data)["rust_calls"] == 1
    assert "event fitness requires" in (out / "compare.html").read_text()
    assert "stats.bayesian_blocks" in (out / "compare.html").read_text()
    data["profile"]["operations"][0]["operation"] = "fit<script>alert()</script>"
    content = reports.files(data)["compare.html"]
    assert b"<script>alert()" not in content and b"&lt;script&gt;" in content
    data["profile"]["operations"][0]["calls"] = 0
    with pytest.raises(ValueError, match="profiled operation"):
        reports.summarize(data)
    data["profile_output"] = "0" * 64
    with pytest.raises(ValueError, match="profile output"):
        reports.summarize(data)


def test_compare_refuses_profiler_dependent_results(tmp_path):
    (tmp_path / "unstable.py").write_text(
        "import sys\n"
        "m = getattr(sys, 'monitoring', None)\n"
        "print(sys.getprofile() is not None or (m and m.get_tool(m.PROFILER_ID) is not None))\n"
    )
    result = run(
        tmp_path, "profile", "--compare", "new", "--scope", "bayesian-blocks", "unstable.py"
    )
    assert result.returncode != 0 and "profiling changed" in result.stderr
    assert "stdout" in result.stderr
    assert not (tmp_path / "new").exists()


def test_existing_profiler_keeps_control(tmp_path):
    script = tmp_path / "unexecuted.py"
    script.write_text("raise AssertionError('script must not run')\n")
    output = tmp_path / "trace"
    with cProfile.Profile(), pytest.raises(SystemExit, match="active profiler"):
        profile.main("profile", ["--json", str(output), str(script)])
    assert not output.exists()


def test_real_ztf_mixed_dispatch_and_every_output_byte(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = root / "examples/ztf_blocks.py"
    epochs = root / "docs/benchmarks/keller_sample/epochs.csv"
    for mode, options in [("original", []), ("candidate", ["--scope", "bayesian-blocks"])]:
        run_info = tmp_path / f"{mode}.json"
        output = tmp_path / f"{mode}.csv"
        proc = run(tmp_path, "profile", *options, "--json", run_info, script, epochs, output)
        assert proc.returncode == 0 and proc.stderr == "", proc.stderr
        assert proc.stdout == "20,879 observations in 84 light curves, 3,346 boundaries\n"
        assert hashlib.sha256(output.read_bytes()).hexdigest() == (
            "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff"
        )
        info = json.loads(run_info.read_text())
        assert profile._suggestions(info) == ["bayesian-blocks"]
        entry = next(r for r in info["operations"] if r["operation"] == "stats.bayesian_blocks")
        assert entry["calls"] == 84
        if mode == "original":
            assert not info["dispatch"]
        else:
            fallback, rust = info["dispatch"]
            assert (fallback["backend"], fallback["calls"]) == ("astropy", 2)
            assert (rust["backend"], rust["calls"]) == ("rust", 82)
            assert fallback["reason"].startswith("measurement fitness requires 2")


def test_archived_profile_inputs_replay_and_negative_decision():
    root = Path(__file__).resolve().parents[1]
    folder = root / "docs/benchmarks/adoption"
    reports.verify(folder)
    data = json.loads((folder / "report.json").read_bytes())
    measurements = data["measurements"]
    script = root / "examples/ztf_blocks.py"
    inputs = folder.parent / "keller_sample/epochs.csv"
    assert measurements["script_sha256"] == hashlib.sha256(script.read_bytes()).hexdigest()
    assert measurements["input_files"] == [
        dict(
            position=1,
            bytes=inputs.stat().st_size,
            sha256=hashlib.sha256(inputs.read_bytes()).hexdigest(),
        )
    ]
    expected = "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff"
    assert measurements["observed"]["tree"] == reports.fingerprint(
        [("edges.csv", 105063, expected)]
    )
    assert len(measurements["visits"]) == 13
    assert measurements["scopes"] == ["bayesian-blocks"]
    assert data["summary"]["verdict"].startswith("Speedup withheld")
    assert data["summary"]["rust_calls"] == 82
