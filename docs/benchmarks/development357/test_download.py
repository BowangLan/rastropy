"""Offline transport checks for the large FITS input."""

from pathlib import Path
from subprocess import CompletedProcess

import pytest

from docs.benchmarks.development357 import download


@pytest.mark.parametrize("failure", ["timeout", "short", "no_range", "both"])
def test_verified_chunks(tmp_path, monkeypatch, failure):
    data = bytes(range(37))
    calls = []

    def curl(cmd, **kwargs):
        start, end = map(int, cmd[cmd.index("--range") + 1].split("-"))
        target = Path(cmd[cmd.index("-o") + 1])
        first = download.HOSTS[0] in cmd[-1]
        calls.append((start, end, first))
        code = 0
        status = "206"
        body = data[start : end + 1]
        if start == 8 and (first or failure == "both"):
            if failure == "no_range":
                status = "200"
            elif failure == "timeout":
                code = 28
            else:
                body = body[:-1]
        target.write_bytes(body)
        return CompletedProcess(cmd, code, status, "")

    monkeypatch.setattr(download, "CHUNK", 8)
    monkeypatch.setattr(download.subprocess, "run", curl)
    if failure == "both":
        with pytest.raises(OSError, match="bytes 8-15"):
            download.fetch("dr16/test.fits", len(data), tmp_path)
        assert not list(tmp_path.iterdir())
    else:
        download.fetch("dr16/test.fits", len(data), tmp_path)
        assert (tmp_path / "test.fits").read_bytes() == data
        assert sorted(calls) == sorted(
            [(i, min(i + 7, len(data) - 1), True) for i in range(0, len(data), 8)]
            + [(8, 15, False)]
        )
