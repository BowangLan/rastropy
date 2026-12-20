"""Acquire pinned public JWST rate files and derive the groups from raw primary cards."""

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha

HERE = Path(__file__).resolve().parent
INDEX = "924f6088ad94ba0265e6f250762e8d68f6eed03b60febdf466abe0701c814a57"
URL = "https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:JWST/product/"


def files():
    path = HERE / "input.json"
    require(sha(path) == INDEX, "file list")
    pins = json.loads(path.read_bytes())
    require(len(pins) == 15 and list(pins) == sorted(pins), "input order")
    for name, details in pins.items():
        require(
            re.fullmatch(r"jw01128006001_0310[2aceg]_0000[123]_nrs2_rate\.fits", name),
            "rate filename",
        )
        require(
            details["size"] == 2710080 and re.fullmatch("[0-9a-f]{64}", details["sha256"]),
            "file data",
        )
    return pins


def identity(directory, fetch=False):
    if fetch:
        directory.mkdir(parents=True, exist_ok=True)
    pins = files()
    for name, details in pins.items():
        path = directory / name
        if fetch and not path.exists():
            with tempfile.TemporaryDirectory(dir=directory) as work:
                dest = Path(work) / name
                subprocess.run(
                    [
                        "curl",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--location",
                        "--proto",
                        "=https",
                        "--connect-timeout",
                        "20",
                        "--max-time",
                        "200",
                        "--retry",
                        "3",
                        "--max-filesize",
                        str(details["size"]),
                        "--output",
                        str(dest),
                        URL + name,
                    ],
                    check=True,
                )
                require(sha(dest) == details["sha256"], f"archive contents changed for {name}")
                dest.replace(path)
        require(path.stat().st_size == details["size"] and sha(path) == details["sha256"], name)
    return {"manifest": INDEX, "count": len(pins), "bytes": sum(v["size"] for v in pins.values())}


def raw_values(path):
    with path.open("rb") as stream:
        data = stream.read(7 * 2880)
    require(data[225 * 80 :] == b"END".ljust(7 * 2880 - 225 * 80), "primary padding")
    result = {}
    for pos in range(0, 225 * 80, 80):
        line = data[pos : pos + 80].decode("ascii")
        name = line[:8].rstrip()
        if not name:
            continue
        require(name not in result and line[8:10] == "= ", "duplicate or invalid name")
        result[name] = line[10:]
    require(len(result) == 183 and "IS_IMPRT" not in result, "keyword census")
    fields = {}
    for name in ["EXP_TYPE", "DETECTOR", "FILTER", "GRATING", "FXD_SLIT", "PROGRAM", "PATTTYPE"]:
        matched = re.fullmatch(r"'([A-Z0-9_ -]+)' *(?:/.*)?", result[name])
        require(matched is not None, f"text {name}")
        fields[name] = matched[1].rstrip()
    for name in ["PATT_NUM", "SUBPXPTS"]:
        matched = re.fullmatch(r" *([123]) *(?:/.*)?", result[name])
        require(matched is not None, f"position {name}")
        fields[name] = int(matched[1])
    require(fields["EXP_TYPE"] == "NRS_FIXEDSLIT" and fields["SUBPXPTS"] == 1, "fixed slit")
    return fields


def oracle(directory):
    inputs = identity(directory)
    fields = {name: raw_values(directory / name) for name in files()}
    sets = {}
    for name, row in fields.items():
        key = row["DETECTOR"], row["FILTER"], row["GRATING"], row["FXD_SLIT"]
        sets.setdefault(key, []).append(name)
    require(len(sets) == 5 and all(len(v) == 3 for v in sets.values()), "settings")
    output = []
    for key, members in sets.items():
        for name in members:
            row = fields[name]
            output.append(
                [name, row["PROGRAM"], list(key), row["PATTTYPE"], row["PATT_NUM"] - 1, members, []]
            )
    output.sort(key=lambda row: row[0])
    return dict(
        inputs=inputs,
        detector=[r["DETECTOR"] for r in fields.values()],
        select=[sets[("NRS2", "F170LP", "G235M", "S200A1")], []],
        groups=output,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        identity(args.directory, True)
    print(json.dumps(oracle(args.directory), indent=2, sort_keys=True))
