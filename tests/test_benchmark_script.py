"""Local script comparison, cold-start clocks, observable outputs and chart replay."""

import json
import os
from collections import Counter
from itertools import permutations
from pathlib import Path
from xml.etree import ElementTree

import pytest

import rastropy
from rastropy import _benchmark_report as reports
from rastropy import benchmark as runner


def sample(*, speed=2, repeat=1, native=True):
    observed = {
        "files": 1,
        "bytes": 3,
        "tree": "a" * 64,
        "stdout": "b" * 64,
        "stdout_bytes": 8,
        "stderr": "c" * 64,
        "stderr_bytes": 0,
    }
    dispatch = [dict(operation="f<plot>", backend="rust", reason="<script>oops", calls=17)]
    scale = dict(stock=1, repeat=repeat, rastropy=speed)
    blocks = []
    for i, order in enumerate((reports.ARMS, *reports.schedule(12))):
        blocks.append(
            [
                dict(
                    arm=a,
                    wall_ns=7 if i == 0 else round((i + 1) * 1e6 / scale[a]),
                    output=reports.fingerprint(observed),
                    dispatch=dispatch if native and i == 0 and a == "rastropy" else [],
                )
                for a in order
            ]
        )
    return dict(
        schema=1,
        script='x"<b>.py',
        script_sha256="a" * 64,
        arguments_sha256="b" * 64,
        input_files=[],
        scopes=["fits-header-edits"],
        versions=dict(python="3", astropy="7", numpy="2", rastropy="0"),
        system=dict(threads=1, os="test", machine="test"),
        rounds=12,
        observed=observed,
        visits=blocks,
    )


def test_schedule_balance_and_intervals():
    orders = list(reports.schedule(120))
    for i in range(0, len(orders), 6):
        assert Counter(orders[i : i + 6]) == Counter(permutations(reports.ARMS))
    assert orders == list(reports.schedule(120))
    result = reports.summarize(sample())
    assert result["median_ns"] == dict(stock=7_500_000, rastropy=3_750_000, repeat=7_500_000)
    assert result["stock_over_rastropy"] == [2.0, 2.0, 2.0]
    assert result["stock_over_repeat"] == [1.0] * 3
    assert result["rust_calls"] == 17


@pytest.mark.parametrize(
    "settings,expected",
    [
        ({}, "2.00× faster"),
        ({"speed": 1.03}, "No clear change"),
        ({"speed": 0.8}, "25.0% more time"),
        ({"native": False}, "No Rust dispatch"),
        ({"repeat": 1.2}, "Speedup withheld"),
        ({"repeat": 0.83}, "Speedup withheld"),
    ],
)
def test_report_decisions_and_escaping(settings, expected):
    report = sample(**settings)
    contents = reports.files(report)
    html = contents["compare.html"].decode()
    svg = ElementTree.fromstring(contents["comparison.svg"])
    assert expected in html and expected in svg.find("{*}title").text
    assert "<script>" not in html and "x&quot;&lt;b&gt;" in html
    bars = svg.findall("{*}g")
    assert [g.get("class") for g in bars] == ["stock", "rastropy", "repeat"]
    if not settings:
        assert [float(g.find("{*}rect").get("width")) for g in bars] == [357, 178.5, 357]


def test_paired_statistic_uses_corresponding_rounds():
    example = sample()
    # Medians of 1, 1, 100 / 1, 100, 100 give 0.01. Paired ratios give 1.
    for i, block in enumerate(example["visits"][1:]):
        for row in block:
            row["wall_ns"] = ([1, 100, 100] if row["arm"] == "rastropy" else [1, 1, 100])[i % 3]
    summary = reports.summarize(example)
    assert summary["stock_over_rastropy"][0] == 1
    assert summary["median_ns"]["rastropy"] == 100


@pytest.mark.parametrize(
    "error", ["order", "digest", "clock", "trace", "missing", "arm", "metadata"]
)
def test_refuses_bad_measurements(error):
    s = sample()
    row = s["visits"][2][0]
    if error == "order":
        s["visits"][3].reverse()
    if error == "digest":
        row["output"] = "f" * 64
    if error == "clock":
        row["wall_ns"] = True
    if error == "trace":
        row["dispatch"] = s["visits"][0][-1]["dispatch"]
    if error == "missing":
        s["visits"].pop()
    if error == "arm":
        row["arm"] = "other"
    if error == "metadata":
        s["observed"]["bytes"] = 0
    with pytest.raises(ValueError):
        reports.files(s)


@pytest.mark.parametrize("name", ["report.json", "comparison.svg", "compare.html"])
def test_replay_does_not_execute_scripts(name, tmp_path, monkeypatch):
    def reject(*args):
        pytest.fail("must not execute script")

    monkeypatch.setattr(runner, "_visit", reject)
    for file, body in reports.files(sample()).items():
        (tmp_path / file).write_bytes(body)
    runner.main(["--check", str(tmp_path)])
    path = tmp_path / name
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(SystemExit, match="inconsistent"):
        runner.main(["--check", str(tmp_path)])


def test_file_tree_and_stream_identity(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (tmp_path / "stdout").touch()
    (tmp_path / "stderr").write_bytes(b"diagnostic\n")
    with pytest.raises(ValueError, match="no observable"):
        runner._observe(work)
    (work / "sub").mkdir()
    (work / "sub/file").write_bytes(b"a")
    (work / "second").write_bytes(b"b")
    original = runner._observe(work)
    assert original["bytes"] == original["files"] == 2
    assert original["stderr_bytes"] == 11
    (work / "second").unlink()
    (work / "second").write_bytes(b"b")
    assert runner._observe(work) == original
    (work / "second").write_bytes(b"a")
    assert runner._observe(work)["tree"] != original["tree"]
    (work / "second").rename(work / "renamed")
    (work / "renamed").write_bytes(b"b")
    assert runner._observe(work)["tree"] != original["tree"]
    (work / "renamed").rename(work / "second")
    (work / "empty").mkdir()
    assert runner._observe(work)["tree"] != original["tree"]
    (work / "empty").rmdir()
    (tmp_path / "stderr").write_bytes(b"DIAGNOSTIC\n")
    assert runner._observe(work)["stderr"] != original["stderr"]


@pytest.mark.skipif(os.name != "posix", reason="requires symlinks and named pipes")
@pytest.mark.parametrize("kind", ["link", "fifo"])
def test_no_indirection_or_special_files(kind, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    if kind == "link":
        (work / "file").symlink_to(tmp_path)
    else:
        os.mkfifo(work / "file")
    with pytest.raises(ValueError, match="regular files"):
        runner._observe(work)


@pytest.mark.parametrize(
    "args",
    [
        ["--scope", "missing"],
        ["--rounds", "1"],
        ["--scope", "tables", "--scope", "tables-aggregate"],
        ["--timeout", "0"],
        ["--threads", "-1"],
        ["--scope", "tables", "--rounds", "7"],
        ["--scope", "tables", "--timeout", "0"],
        ["--scope", "tables", "--threads", "0"],
    ],
)
def test_invalid_launch(args, tmp_path):
    with pytest.raises(SystemExit) as ex:
        runner._arguments(["--out", str(tmp_path / "fresh"), *args, __file__])
    assert ex.value.code == 2


def cli(tmp_path, source, scope="bayesian-blocks"):
    script = tmp_path / "run example.py"
    script.write_text(source)
    return [
        "--rounds",
        "6",
        "--out",
        str(tmp_path / "report"),
        "--scope",
        scope,
        str(script),
    ]


@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(Path(rastropy.__file__).resolve().parents[1]))
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)


@pytest.mark.parametrize(
    "scope",
    ["bayesian-blocks"]
    + (["fits-header-edits"] if "accelerate_fits_header_edits" in rastropy.__all__ else []),
)
def test_paired_subprocess_and_report(tmp_path, installed, scope):
    args = cli(
        tmp_path,
        """
import sys
from pathlib import Path
import numpy as np
from astropy.io import fits
from astropy.stats import bayesian_blocks
assert list(Path.cwd().iterdir())==[]
h=fits.Header([("NAXIS",1),("NAXIS1",3)]+[("USER",i) for i in range(24)])
h.strip()
assert len(h)==24
assert sys.argv[2:]==["--scope","unrelated","two words",""]
Path("out").mkdir()
edges=bayesian_blocks(np.arange(32.),np.zeros(32),1.,fitness="measures")
Path("out/maps").write_bytes(Path(sys.argv[1]).read_bytes()+h.tostring().encode()+edges.tobytes())
print("fixed warning",file=sys.stderr)
print("ok")
""",
        scope,
    )
    path = tmp_path / "not-recorded.fits"
    path.write_bytes(b"test input")
    runner.main([*args, str(path), "--scope", "unrelated", "two words", ""])
    root = tmp_path / "report"
    content = (root / "report.json").read_text()
    assert str(path) not in content and "two words" not in content
    data = json.loads(content)
    obs = data["measurements"]
    assert obs["input_files"] == [dict(position=1, bytes=10, sha256=runner._digest(path))]
    assert obs["observed"]["files"] == 1
    assert obs["observed"]["stdout_bytes"] == 3
    assert len(obs["visits"]) == 7 and data["summary"]["rust_calls"] == 1
    runner.main(["--check", str(root)])
    with pytest.raises(SystemExit) as exc:
        runner.main(args)
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "program,error",
    [
        ("print('single')\nraise SystemExit(11)", "failed with exit 11"),
        ("import time\ntime.sleep(20)", "exceeded"),
        ("import sys\nprint('rastropy' in sys.modules)", "stdout"),
        ("import sys\nprint('same')\nprint('rastropy' in sys.modules,file=sys.stderr)", "stderr"),
        ("import sys\nopen('x','w').write(str('rastropy' in sys.modules))", "tree"),
        ("pass", "no observable"),
    ],
)
def test_failed_run_does_not_publish(program, error, tmp_path, installed):
    args = cli(tmp_path, program)
    if error == "exceeded":
        args = ["--timeout", "1", *args]
    with pytest.raises(SystemExit, match=error):
        runner.main(args)
    assert not (tmp_path / "report").exists()


@pytest.mark.parametrize("change_script", [True, False])
def test_script_or_input_changed(change_script, tmp_path, monkeypatch):
    args = cli(tmp_path, "print('science')")
    data = tmp_path / "catalog"
    data.write_bytes(b"abc")

    def visit(opts, *_):
        (Path(opts.script[0]) if change_script else data).write_bytes(b"def")
        return {}, {"same": 1}

    monkeypatch.setattr(runner, "_visit", visit)
    with pytest.raises(SystemExit, match="changed during"):
        runner.main([*args, str(data)])
    assert not (tmp_path / "report").exists()


def test_positive_duration_never_rounds_to_a_full_hundred_percent_saved():
    record = sample(speed=10000)
    assert reports.summarize(record)["verdict"].endswith(">99.9% less time")
    for name, output in reports.files(record).items():
        assert b"100.0% less time" not in output, name
        assert b"99.9% less time" in output, name
