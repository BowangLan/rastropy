"""Exercise the ten-file tutorial without accessing MAST during tests."""

from pathlib import Path

import pytest

from docs.benchmarks.development370 import fetch_cos as demo


def products():
    return {k: s for k, s in demo.files().items() if s["group"] in {"list", "hst"}}


def test_checked_download_then_reuse(tmp_path, monkeypatch):
    entries = products()
    saved = {}

    def capture(command, check):
        assert check is True
        dest = Path(command[command.index("-o") + 1])
        spec = entries[dest.name]
        assert command[-1] == demo.MAST + "HST/product/" + dest.name
        assert int(command[command.index("--max-filesize") + 1]) == spec["size"]
        assert dest.parent.parent == tmp_path and not dest.exists()
        with dest.open("xb") as out:
            out.truncate(spec["size"])
        assert dest.name not in saved
        saved[dest.name] = dest.stat().st_ino

    monkeypatch.setattr(demo.subprocess, "run", capture)
    monkeypatch.setattr(demo, "sha", lambda p: entries[p.name]["sha256"])
    demo.fetch_cos(tmp_path)
    demo.fetch_cos(tmp_path)
    assert {p.name: p.stat().st_ino for p in tmp_path.iterdir()} == saved
    assert len(saved) == 10 and all(p.stat().st_nlink == 1 for p in tmp_path.iterdir())


@pytest.mark.parametrize("existing", [True, False])
@pytest.mark.parametrize("short", [True, False])
def test_wrong_digest_or_length(tmp_path, monkeypatch, existing, short):
    name, spec = next(iter(products().items()))
    path = tmp_path / name
    bad = b"?" * (spec["size"] - int(short))

    def corrupt(command, check):
        assert not existing
        Path(command[command.index("-o") + 1]).write_bytes(bad)

    if existing:
        path.write_bytes(bad)
    monkeypatch.setattr(demo.subprocess, "run", corrupt)
    with pytest.raises(ValueError, match=name):
        demo.fetch_cos(tmp_path)
    assert list(tmp_path.iterdir()) == ([path] if existing else [])
    if existing:
        assert path.read_bytes() == bad


def test_destination_appears_during_download(tmp_path, monkeypatch):
    name, spec = next(iter(products().items()))
    path = tmp_path / name

    def race(command, check):
        Path(command[command.index("-o") + 1]).write_bytes(bytes(spec["size"]))
        path.write_bytes(b"owner data")

    monkeypatch.setattr(demo.subprocess, "run", race)
    monkeypatch.setattr(demo, "sha", lambda p: spec["sha256"])
    with pytest.raises(FileExistsError):
        demo.fetch_cos(tmp_path)
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"owner data"
