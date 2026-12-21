"""Offline linkage of public downloads, workflow records and installation examples."""

import hashlib
import json
import re
from itertools import product
from pathlib import Path

import pytest
from packaging.requirements import Requirement

from docs.benchmarks.release_replay import public

DOC = (public.ROOT / "docs/wheels.md").read_text()
PAGE = (public.ROOT / "docs/guide/setup.md").read_text()
DEPS = public.INDEX / "timeseries.txt"
MANIFEST = json.loads((public.INDEX / "builds.json").read_bytes())
ACTUAL = [Requirement(line) for line in DEPS.read_text().splitlines() if not line.startswith("#")]
HOSTS = {
    ("linux", "x86_64"): ("ubuntu-24.04", "manylinux_2_28_x86_64"),
    ("linux", "aarch64"): ("ubuntu-24.04-arm", "manylinux_2_28_aarch64"),
    ("darwin", "arm64"): ("macos-15", "macosx_11_0_arm64"),
}


def test_release_fingerprints_and_commands():
    archive = public.INDEX / "SHA256SUMS"
    lines = [row.split() for row in archive.read_text().splitlines()]
    hashes = {name: sha for sha, name in lines}
    assert len(lines) == len(hashes) == len(set(hashes.values())) == 10
    digest = hashlib.sha256(DEPS.read_bytes()).hexdigest()
    assert digest == "e8bcdf71540fba38ee9ef9e7cc0a4e42ae9b8da8d877d5f79c692ec3ea6a0e4e"
    assert digest == hashes.pop(DEPS.name) and f"{digest}  timeseries.txt" in DOC
    builds = MANIFEST["wheels"]
    assert len(ACTUAL) == len(builds) == len({b["id"] for b in builds}) == 9
    assert {b["name"]: b["sha"] for b in builds} == hashes
    assert len({b["aid"] for b in builds}) == len({b["archive"] for b in builds}) == 9
    assert all(re.fullmatch("[a-f0-9]{64}", b["archive"]) for b in builds)
    assert MANIFEST["tag"] == public.TAG
    assert MANIFEST["revision"] == "b6811fd329935f35aeb3ea7221e571f1f678d418"
    assert MANIFEST["revision"] in DEPS.read_text()
    assert MANIFEST["run"] == 50703734838
    url = public.BASE + "/timeseries.txt"
    assert MANIFEST["req"] == url
    for page in (DOC, PAGE):
        assert MANIFEST["page"] in page
        assert f"uv pip install --only-binary :all: -r {url}" in page
    assert f"uv add --python 3.12 --no-build --raw-sources -r {url}" in DOC


@pytest.mark.parametrize(
    ("system", "machine", "minor"),
    list(
        product(
            ("linux", "darwin", "win32"),
            ("x86_64", "aarch64", "arm64", "AMD64"),
            range(10, 15),
        )
    ),
)
def test_markers_select_one_compatible_wheel_or_skip(system, machine, minor):
    py = f"3.{minor}"
    env = dict(sys_platform=system, platform_machine=machine, python_version=py)
    entries = [r for r in ACTUAL if r.marker is None or r.marker.evaluate(env)]
    if minor not in (11, 12, 13) or (system, machine) not in HOSTS:
        assert not entries
        return
    host, platform = HOSTS[system, machine]
    (req,) = entries
    assert req.name == "rastropy" and req.extras == {"timeseries"} and req.url in DOC
    name = f"rastropy-0.13.0-cp3{minor}-cp3{minor}-{platform}.whl"
    (row,) = [b for b in MANIFEST["wheels"] if b["name"] == name]
    assert (row["host"], row["machine"], row["system"]) == (host, machine, system)
    assert (row["platform"], row["python"]) == (platform, py)
    assert req.url == row["url"] == f"{public.BASE}/{name}#sha256={row['sha']}"
    assert f"/actions/runs/{MANIFEST['run']}/job/{row['id']}" in DOC
    assert row["passed"] == (2169 if machine == "x86_64" else 1519)
    assert Path(req.url.split("#", 1)[0]).name == name


def test_installation_example(capsys):
    (code,) = re.findall(r"```python\n(.*?)```", DOC, re.S)
    env = {}
    exec(compile(code, "docs/wheels.md", "exec"), env)
    assert "[0.0, 39.5, 79.5, 119.0]" in capsys.readouterr().out
    assert sum(env["calls"].values()) == 1
    (operation,) = env["calls"]
    assert operation[0] == "stats.bayesian_blocks"
