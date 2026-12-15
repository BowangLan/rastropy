"""Re-execute the two offline Kepler-69 roles in fresh processes and compare them."""

import argparse
import importlib.metadata
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from capture import CELLS, NOTEBOOK_SHA, THREADS, execute_and_save_cell, pin, read, write

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / "development209" / "raw"
NOTEBOOK = HERE / "exoplanets-identifying-transiting-planet-signals.ipynb"


def check_inputs():
    assert pin(NOTEBOOK)["sha256"] == NOTEBOOK_SHA
    files = read(HERE / "data.json")
    assert len(files) == 18
    for rel, sha in files.items():
        assert pin(RAW / rel)["sha256"] == sha, rel
    return files


def execute(directory, installation, binning=False):
    import IPython
    import lightkurve as lk
    import matplotlib
    import numpy as np
    import requests
    from astropy.table import Table
    from base_snapshot import BlobStore
    from frontend209 import create_shell
    from IPython.utils.capture import capture_output
    from observer209 import Snapshot

    inputs = check_inputs()
    code = [
        (i, "".join(cell["source"]))
        for i, cell in enumerate(read(NOTEBOOK)["cells"])
        if cell["cell_type"] == "code"
    ]
    assert tuple(i for i, _ in code) == CELLS
    assert "rastropy" not in sys.modules
    shell = create_shell()
    folder = directory / "observations"
    folder.mkdir()
    store = BlobStore(folder / "blobs", np, 480 * 2**20)
    table = Table.read(RAW / "kepler69-query209/search-table.ecsv", format="ascii.ecsv")
    expected = sorted(Path(p).name for p in inputs if p.endswith(".fits"))
    assert len(table) == 17 and sorted(table["productFilename"]) == expected
    calls, network = [], []

    def offline(*args, **kwargs):
        assert args == ("Kepler-69",) and kwargs == dict(author="Kepler", cadence="long")
        assert not calls
        calls.append([args, kwargs])
        return lk.SearchResult(table.copy(copy_data=True))

    def deny(*args, **kwargs):
        network.append("unexpected HTTP request")
        raise RuntimeError(network[-1])

    result = {
        "notebook": pin(NOTEBOOK),
        "offline_policy": inputs,
        "frontend": {
            "IPython": IPython.__version__,
            "matplotlib": matplotlib.__version__,
            "lightkurve": lk.__version__,
            "numpy": np.__version__,
            "astropy": importlib.metadata.version("astropy"),
            "active_mime": list(shell.display_formatter.active_types),
        },
        "source_rewritten": False,
        "cells": [],
    }
    scope, clips, labels = nullcontext(), nullcontext(), nullcontext()
    if installation is not None:
        sys.path.insert(0, str(installation))
        import rastropy
        from rastropy import _native

        for module in (rastropy, _native):
            assert Path(module.__file__).resolve().is_relative_to(installation)
        result["native"] = pin(_native.__file__)
        scope = rastropy.accelerate_transit_search()
        clips = rastropy.accelerate_sigma_clip()
        labels = (
            rastropy.accelerate_binning_pipeline(mean=True)
            if binning
            else rastropy.accelerate_indexed_slicing()
        )

    original = lk.search_lightcurve, lk.conf.cache_dir, requests.Session.request
    with (
        patch.object(lk, "search_lightcurve", offline),
        lk.conf.set_temp("cache_dir", str(RAW / "kepler69-acquisition209")),
        patch.object(requests.Session, "request", deny),
        scope,
        clips,
        labels,
    ):
        for ordinal, (index, source) in enumerate(code):
            row = execute_and_save_cell(
                shell, store, folder, ordinal, index, source, capture_output, Snapshot
            )
            result["cells"].append(row)
            if not row["execution_success"]:
                raise RuntimeError(f"Failed at cell {index}, see {folder}")
    assert original == (lk.search_lightcurve, lk.conf.cache_dir, requests.Session.request)
    assert len(calls) == 1 and not network and inputs == check_inputs()
    result["actual_backend_after_magic"] = matplotlib.get_backend()
    result["offline_observation"] = dict(query_calls=calls, network=network, restored=True)
    result["units_completed"] = len(result["cells"])
    if installation is not None:
        result["last_transit_workers"] = scope.last_workers
        result["candidate_dispatch"] = dict(
            accepted=scope.accepted, declined=scope.declined, restored=scope.restored
        )
        assert clips.restored and labels.restored and not labels.issues
        result["clipping"] = dict(
            accepted=clips.accepted, declined=clips.declined, restored=clips.restored
        )
        if binning:
            result["binning"] = labels.snapshot()
            result["indices"] = result["binning"]["index"]
        else:
            result["indices"] = labels.snapshot()
        result["status"] = "complete_scoped17cell_candidate_under_declared_offline_policy"
    else:
        assert "rastropy" not in sys.modules
        result["status"] = "complete_original17cell_reference_under_declared_offline_policy"
    write(folder / "result.json", result)


def pair(output, wheel, binning=False):
    sys.path.insert(0, str(HERE.parents[3]))
    from benchmarks.verify_transit_replay import compare

    output.mkdir(parents=True)
    installation = output / "installed"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-deps",
            "--python",
            sys.executable,
            "--target",
            str(installation),
            str(wheel),
        ],
        check=True,
    )
    roles = [output / "reference", output / "candidate"]
    digests = []
    for role in roles:
        role.mkdir()
        env = dict(os.environ, PYTHONHASHSEED="0", MPLBACKEND="Agg", PYTHONPATH="")
        env.update({k: "1" for k in THREADS})
        for var in ("MPLCONFIGDIR", "IPYTHONDIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
            (role / var).mkdir()
            env[var] = str(role / var)
        command = [sys.executable, "-s", "-B", __file__, "--child", "--output", str(role)]
        if role == roles[1]:
            command.extend(["--installation", str(installation)])
            if binning:
                command.append("--binning")
        print(f"Running {role.name}", flush=True)
        completed = subprocess.run(command, env=env, check=True)
        terminal = role / "terminal.json"
        write(
            terminal,
            dict(
                portable_replay=True,
                returncode=completed.returncode,
                files=[pin(p) for p in sorted((role / "observations").rglob("*")) if p.is_file()],
            ),
        )
        digests.append(pin(terminal)["sha256"])
    report = compare(roles, digests, portable=True)
    candidate = read(roles[1] / "observations/result.json")
    report["clipping"] = candidate["clipping"]
    report["indices"] = candidate["indices"]
    if binning:
        report["binning"] = candidate["binning"]
    report["wheel"] = pin(wheel)
    report["native"] = read(roles[1] / "observations/result.json")["native"]
    write(output / "comparison.json", report)
    print(f"Compared {len(report['cells'])} cells, see {output / 'comparison.json'}")
    return int(not report["selected_observations_match"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without Python optimization to enforce checks")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument(
        "--binning", action="store_true", help="Use the combined binning, gap and index scope"
    )
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--installation", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        execute(args.output, args.installation, args.binning)
    elif not args.wheel or not args.wheel.is_file():
        parser.error("provide --wheel pointing to a locally built wheel")
    else:
        raise SystemExit(pair(args.output.resolve(), args.wheel.resolve(), args.binning))
