"""Compare complete saved Kepler-69 replay roles, including every array and plot."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

CELLS = (4, 8, 10, 11, 15, 17, 19, 23, 25, 27, 29, 32, 34, 36, 38, 39, 45)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def verify(role, expected_terminal, *, portable=False):
    terminal = role / "terminal.json"
    assert digest(terminal) == expected_terminal
    t = load(terminal)
    if portable:
        assert t["portable_replay"] is True and t["returncode"] == 0
    else:
        proc = t["process"]
        assert t["outer_exit"] == proc["returncode"] == 0
        assert proc["owned_tree_empty"] and proc["owned_group_empty"]
        assert proc["resource_violation"] is proc["parent_exception"] is None
    folder = role / "observations"
    result = load(folder / "result.json")
    assert result["source_rewritten"] is False
    assert result["units_completed"] == len(result["cells"]) == len(CELLS)
    assert result["offline_observation"]["restored"]
    recorded = {}
    for row in t["files"]:
        parts = Path(row["path"]).parts
        if "observations" in parts:
            rel = Path(*parts[parts.index("observations") + 1 :])
            assert ".." not in rel.parts and rel not in recorded
            recorded[rel] = row
    assert set(recorded) == {p.relative_to(folder) for p in folder.rglob("*") if p.is_file()}
    for rel, row in recorded.items():
        path = folder / rel
        assert path.resolve().is_relative_to(folder.resolve()) and not path.is_symlink()
        assert path.stat().st_size == row["bytes"] and digest(path) == row["sha256"]
    return result, recorded


def checked_arrays(snapshot, role, recorded, cache):
    numeric = objects = 0
    for row in snapshot["arrays"]:
        if "typed_referents" in row:
            assert len(row["typed_referents"]) == np.prod(row["shape"])
            objects += 1
            continue
        blob = row["blob"]
        rel = Path(blob["file"])
        assert recorded[rel]["sha256"] == blob["sha256"]
        assert recorded[rel]["bytes"] == blob["bytes"]
        if rel not in cache:
            a = np.load(role / "observations" / rel, allow_pickle=False)
            cache[rel] = (
                a.dtype.str,
                list(a.shape),
                a.nbytes,
                hashlib.sha256(a.tobytes()).hexdigest(),
            )
        assert cache[rel] == (
            row["dtype"],
            row["shape"],
            row["payload_bytes"],
            row["payload_sha256"],
        )
        numeric += 1
    return numeric, objects


def compare(roles, digests, *, portable=False):
    if not __debug__:
        raise RuntimeError("verification requires Python assertions")
    (a, af), (b, bf) = [
        verify(p, sha, portable=portable) for p, sha in zip(roles, digests, strict=True)
    ]
    assert a["status"] == "complete_original17cell_reference_under_declared_offline_policy"
    assert b["status"] == "complete_scoped17cell_candidate_under_declared_offline_policy"
    assert b["candidate_dispatch"] == {"accepted": 2, "declined": 0, "restored": True}
    assert a["notebook"] == b["notebook"]
    assert a["offline_policy"] == b["offline_policy"]
    assert a["offline_observation"] == b["offline_observation"]
    assert a["frontend"] == b["frontend"]
    assert a["actual_backend_after_magic"] == b["actual_backend_after_magic"]
    caches = [{}, {}]
    counts = []
    png_count = 0
    mismatches = []
    for ordinal, cell in enumerate(CELLS):
        path = f"cell-{cell:02d}"
        displays = load(roles[0] / "observations" / (path + "-display.json"))
        png_count += sum("image/png" in item["data"] for item in displays)
        observations = []
        for role, result, files, cache in zip(roles, (a, b), (af, bf), caches, strict=True):
            folder = role / "observations"
            row = load(folder / (path + ".json"))
            item = result["cells"][ordinal]
            assert item["record"] == files[Path(path + ".json")]
            assert row["execution_success"] is item["execution_success"] is True
            assert row["notebook_cell"] == item["notebook_cell"] == cell
            assert row["error_before_exec"] is row["error_in_exec"] is None
            assert row["ordinal"] == item["ordinal"] == ordinal
            started = load(folder / (path + "-started.json"))
            assert started["original_source_unchanged"] is True
            assert started["notebook_cell"] == cell and started["ordinal"] == ordinal
            assert (
                hashlib.sha256(started["source"].encode()).hexdigest() == row["raw_source_sha256"]
            )
            numeric, objects = checked_arrays(row["snapshot"], role, files, cache)
            row.pop("clocks")
            observations.append(row)
        counts.append({"cell": cell, "numeric_arrays": numeric, "object_arrays": objects})
        left, right = observations
        for key in set(left) | set(right):
            if left.get(key) != right.get(key) or (key in left) != (key in right):
                mismatches.append([cell, key])
        for ext in ("-started.json", "-display.json", ".stdout", ".stderr"):
            file = Path(path + ext)
            if af[file]["sha256"] != bf[file]["sha256"]:
                mismatches.append([cell, str(file)])
    return {
        "portable_replay": portable,
        "inline_pngs_reference": png_count,
        "terminal_sha256": digests,
        "notebook": a["notebook"],
        "cells": counts,
        "numeric_array_references_per_role": sum(c["numeric_arrays"] for c in counts),
        "object_array_references_per_role": sum(c["object_arrays"] for c in counts),
        "unique_numeric_blobs": [len(c) for c in caches],
        "candidate_dispatch": b["candidate_dispatch"],
        "different_observations": mismatches,
        "selected_observations_match": not mismatches,
        "full_state_proven": False,
        "speed_qualified": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roles", type=Path, nargs=2, metavar="ROLE")
    parser.add_argument("--terminal-sha256", nargs=2, required=True)
    parser.add_argument("--portable", action="store_true", help="read a local notebook replay")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.roles, args.terminal_sha256, portable=args.portable)
    with args.output.open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print(json.dumps(report))
    raise SystemExit(0 if report["selected_observations_match"] else 1)
