"""Verify the public wheels in a clean environment via the installed command-line program."""

import argparse
import json
import os
import platform
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from urllib.parse import unquote, urldefrag

from astropy.timeseries.periodograms.bls import _impl

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import release, results
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check.public import installation
from docs.benchmarks.eclipse_grid.study import canonical, digest
from rastropy import _demo_report as render
from scripts.check_preview_routes import doctor

DISABLED = "acceleration disabled by the selected backend or RASTROPY_DISABLE_ACCELERATION"
VERIFIED = "Verified local answers, execution paths, timing calculations and chart.\n"


def cli(directory, disabled):
    """Exercise both commands including the inactive acceleration exit code."""
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("RASTROPY_DISABLE_ACCELERATION", None)
    if disabled:
        env["RASTROPY_DISABLE_ACCELERATION"] = "1"
    command = [str(Path(sys.prefix) / "bin/rastropy"), "demo"]
    statuses = []
    messages = []
    for arg, expected in [("--out", 3 if disabled else 0), ("--check", 0)]:
        run = subprocess.run(
            [*command, arg, str(directory)], capture_output=True, text=True, env=env, timeout=180
        )
        require(not run.stderr and run.returncode == expected, f"{arg} exit {run.returncode}")
        statuses.append(run.returncode)
        messages.append(run.stdout)
    raw = (directory / "timings.json").read_bytes()
    data = json.loads(raw)
    require(raw == canonical(data) + b"\n", "timings encoding")
    chart = directory / "compare.html"
    require(messages == [render.console(data) + f"\nOpen {chart}\n", VERIFIED], "command output")
    return dict(statuses=statuses, data=data, chart=sha(chart))


def check(doc, edition, release_row):
    wheel, probe, built = release_row
    require(
        set(doc) == {"tag", "installation", "reference", "enabled", "disabled", "demo", "fallback"},
        "download record",
    )
    require(doc["tag"] == release.TAGS[edition] and wheel["edition"] == edition, "release")
    installed = doc["installation"]
    require(
        unquote(installed["origin"]) == unquote(urldefrag(wheel["url"]).url)
        and installed["installed"] == wheel["installed"]
        and installed["downloaded"] == wheel["sha"],
        "installed wheel identity",
    )
    require(doc["reference"] == probe["reference_sha256"], "Astropy extension")
    py = doc["enabled"]["versions"]["python"]
    require(py.startswith(wheel["python"] + "."), "installed Python")
    for key in ("enabled", "disabled"):
        c.base.routes(doc[key], key == "disabled")
        expected = deepcopy(probe[key])
        expected["versions"]["python"] = py
        require(canonical(expected) == canonical(doc[key]), "doctor report")
    original = {m: v["answer"] for m, v in built["methods"].items()}
    for key, statuses in [("demo", [0, 0]), ("fallback", [3, 0])]:
        result = doc[key]
        require(
            set(result) == {"statuses", "data", "chart"} and result["statuses"] == statuses,
            "demo and check exit codes",
        )
        report = result["data"]
        require(report["machine"] == dict(built["machine"], python=py), "same binary")
        if key == "demo":
            results.check_report(report, release.RUN.version, original)
        else:
            expected = dict(built, machine=report["machine"], methods={})
            for name, backend in [("blocks", "inactive"), ("eclipse", "astropy")]:
                expected["methods"][name] = dict(
                    route=dict(backend=backend, reason=DISABLED),
                    answer=original[name],
                    visits=[],
                    summary={},
                )
            require(canonical(report) == canonical(expected), "no acceleration when disabled")
        require(result["chart"] == digest(render.page(report)), "HTML chart")
    return doc["demo"]["data"]


def collect(edition, folder, output):
    py = ".".join(platform.python_version().split(".")[:2])
    (host,) = [
        k for k, h in c.base.HOSTS.items() if h[1:3] == (platform.system(), platform.machine())
    ]
    entry = release.read()[edition][c.stem(edition, host, py)]
    doc = dict(
        tag=release.TAGS[edition],
        installation=installation(folder, edition, entry[0]),
        reference=sha(Path(_impl.__file__)),
        enabled=doctor(False),
        disabled=doctor(True),
        demo=cli(folder / "timed", False),
        fallback=cli(folder / "disabled", True),
    )
    check(doc, edition, entry)
    with output.open("xb") as stream:
        stream.write(canonical(doc) + b"\n")
    print("INSTALLED_DEMO_SHA256", py, sha(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=int, choices=(7, 8))
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    collect(**vars(parser.parse_args()))
