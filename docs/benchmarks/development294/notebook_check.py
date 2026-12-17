"""Replay the unmodified Lightkurve notebook in separate stock and scoped processes."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
NOTEBOOK = HERE.parent / "development215" / "notebook"
sys.path.insert(0, str(NOTEBOOK))
from capture import CELLS, THREADS, pin, read, write  # noqa: E402
from check_saved import compare  # noqa: E402


def candidate(role, installed):
    import replay
    from astropy.io.fits import ColDefs

    initial = (ColDefs._init_from_table, ColDefs._init_from_array)
    cell = replay.execute_and_save_cell
    counts = []

    def run_cell(*args):
        import rastropy

        with rastropy.capture_dispatch() as hits, rastropy.accelerate_fits_columns():
            result = cell(*args)
        assert initial == (ColDefs._init_from_table, ColDefs._init_from_array)
        counts.append(
            [args[4], [[*k, n] for k, n in sorted(hits.items()) if k[0] == "fits.columns"]]
        )
        return result

    # Enter only after the worker has checked the installation. The recorder
    # still executes every cell exactly once, including its original source.
    with patch.object(replay, "execute_and_save_cell", run_cell):
        replay.execute(role, installed, binning=True)
    write(role / "dispatch.json", counts)


def run(output, installed):
    from measure import sample

    output.mkdir(parents=True)
    roles = [output / "reference", output / "candidate"]
    print("Stock Astropy", flush=True)
    reference = sample(roles[0], None)
    role = roles[1]
    role.mkdir()
    env = dict(os.environ, PYTHONHASHSEED="0", MPLBACKEND="Agg", PYTHONPATH="")
    env.update({k: "1" for k in THREADS})
    for name in ("MPLCONFIGDIR", "IPYTHONDIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HOME"):
        (role / name).mkdir()
        env[name] = str(role / name)
    cmd = [
        sys.executable,
        "-s",
        "-B",
        __file__,
        str(role),
        "--installed",
        str(installed),
        "--child",
    ]
    print("Rastropy with FITS column scope", flush=True)
    with (role / "stdout").open("xb") as out, (role / "stderr").open("xb") as err:
        proc = subprocess.run(cmd, env=env, stdout=out, stderr=err, check=True)
    terminal = role / "terminal.json"
    files = sorted((role / "observations").rglob("*"))
    write(
        terminal,
        dict(
            portable_replay=True,
            returncode=proc.returncode,
            files=[pin(p) for p in files if p.is_file()],
        ),
    )
    report = compare(roles, [reference["terminal_sha256"], pin(terminal)["sha256"]], portable=True)
    write(output / "comparison.json", report)
    assert report["selected_observations_match"], report["different_observations"]
    state = read(role / "observations/result.json")
    assert state["native"] == pin(state["native"]["path"])
    assert state["last_transit_workers"] == 1
    assert state["clipping"] == dict(accepted=1, declined=0, restored=True)
    assert state["binning"]["restored"] and state["indices"]["restored"]
    assert state["binning"]["reduction_counts_delta"]["default_mean_accepted"] == 21
    assert state["indices"]["counts"]["accepted"] == 21
    dispatch = read(role / "dispatch.json")
    hits = [
        ["fits.columns", "python", "numeric record", 17],
        ["fits.columns", "rust", "binary header", 34],
    ]
    assert dispatch == [[cell, hits if cell == 8 else []] for cell in CELLS], dispatch
    # Keep local file paths and per-run hashes in the output directory.
    del report["terminal_sha256"], report["notebook"]["path"]
    report.update(frontend=state["frontend"], fits=dispatch, clipping=state["clipping"])
    write(output / "notebook.json", report)
    print("Verified 17 cells, including 34 Rust binary header calls", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("This check requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--installed", type=Path, default=HERE.parents[2] / "src")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    (candidate if args.child else run)(args.output.resolve(), args.installed.resolve())
