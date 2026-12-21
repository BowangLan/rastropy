"""Keep the copyable commands, Python markers and public checksums consistent offline."""

import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs/linux-wheels.md").read_text()
RELEASE = ROOT / "docs/releases/preview-20261220-282d7c7"
BASE = f"https://github.com/BowangLan/rastropy/releases/download/{RELEASE.name}"
DEPS = RELEASE / "timeseries.txt"
SUMS = {
    name: sha
    for sha, name in (s.split() for s in (RELEASE / "SHA256SUMS").read_text().splitlines())
}


def test_published_download_commands_and_manifest():
    assert len(SUMS) == 4
    digest = hashlib.sha256(DEPS.read_bytes()).hexdigest()
    assert SUMS[DEPS.name] == digest
    assert f"{digest}  timeseries.txt" in DOC
    url = f"{BASE}/{DEPS.name}"
    install = f"uv pip install --only-binary :all: -r {url}"
    assert install in DOC and "wheels.md" in DOC
    assert RELEASE.name in (ROOT / "docs/wheels.md").read_text()
    assert f"uv add --python 3.12 --no-build --raw-sources -r {url}" in DOC


@pytest.mark.parametrize("minor", range(10, 15))
def test_exactly_one_matching_binary_or_no_candidate(minor):
    requirements = [
        Requirement(line) for line in DEPS.read_text().splitlines() if not line.startswith("#")
    ]
    env = {"python_version": f"3.{minor}"}
    assert len(requirements) == 3
    matched = [r for r in requirements if r.marker is None or r.marker.evaluate(env)]
    if minor in (10, 14):
        assert not matched
        return
    (r,) = matched
    assert r.name == "rastropy" and r.extras == {"timeseries"}
    path = Path(urlsplit(r.url).path)
    abi = f"cp3{minor}"
    assert path.name == f"rastropy-0.13.0-{abi}-{abi}-manylinux_2_28_x86_64.whl"
    assert r.url == f"{BASE}/{path.name}#sha256={SUMS[path.name]}"
    assert r.url in DOC


def test_installed_wheel_example_preserves_astropy_boundaries(capsys):
    (snippet,) = re.findall(r"```python\n(.*?)```", DOC, re.S)
    exec(compile(snippet, "docs/linux-wheels.md", "exec"), {})
    assert "[0.0, 39.5, 79.5, 119.0]" in capsys.readouterr().out
