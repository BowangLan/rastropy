"""Diagnostic only. Profile three current-build matches in the large worker."""

import cProfile
import io
import json
import pstats
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from run import canonical, digest, require, worker


def collect(folder):
    profile = cProfile.Profile()
    log = io.StringIO()
    with (
        patch.object(sys, "stdin", io.StringIO("trace\nstart\nstart\nstop\n")),
        redirect_stdout(log),
    ):
        profile.runcall(worker, folder, "large", "current")
    row, *visits = map(json.loads, log.getvalue().splitlines())
    expected = visits[0]["match"]["evidence"]
    require(
        len(visits) == 3 and all(v["match"]["evidence"] == expected for v in visits), "observations"
    )
    stats = pstats.Stats(profile).strip_dirs().stats

    def key(filename, name):
        (result,) = [k for k in stats if k[0] == filename and k[2] == name]
        return result

    match = key("run.py", "match")
    values = {"total": stats[match][:4]}
    for filename, name in [("run.py", "associate"), ("_sky_offsets.py", "offsets")]:
        values[name] = stats[key(filename, name)][4][match]
    require(all(v[:2] == (3, 3) for v in values.values()), "call counts")
    return dict(
        binary=row["binary"],
        match=digest(canonical(expected)),
        calls=3,
        seconds={k: v[3] for k, v in values.items()},
    )


if __name__ == "__main__":
    print(json.dumps(collect(Path(sys.argv[1]).resolve()), sort_keys=True, indent=2))
