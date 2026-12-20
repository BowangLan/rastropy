"""Pin 29 public FITS files and derive unscaled metadata without Astropy or Rastropy."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development357.download import fetch

HERE = Path(__file__).resolve().parent
INDEX = "1c1102c23d2c717be33f97dba1b5554b9b6f1f219f6a87461250a24ce09246da"
MAST = "https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:"
LEGACY = "https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/"
SIZES = {"jwst": 15, "hst": 8, "list": 2, "sdss": 2, "legacy": 2}
CASES = ("jwst", "hst", "legacy", "sdss")


def files():
    idx = HERE / "inputs.json"
    require(sha(idx) == INDEX, "manifest identity")
    manifest = json.loads(idx.read_bytes())
    require(list(manifest) == sorted(manifest) and len(manifest) == sum(SIZES.values()), "order")
    for name, r in manifest.items():
        require(
            re.fullmatch(r"[\w-]+\.fits", name) and re.fullmatch("[0-9a-f]{64}", r["sha256"]),
            "file",
        )
        require(r["group"] in SIZES and r["size"] % 2880 == 0, "group or size")
    for group, n in SIZES.items():
        require(sum(r["group"] == group for r in manifest.values()) == n, group)
    return manifest


def names(task):
    groups = {"cos": ("list",), "schema": ("legacy", "sdss")}.get(task, (task,))
    rows = files()
    return tuple(n for g in groups for n in rows if rows[n]["group"] == g)


def identity(directory, *, full):
    staged = {}
    for name, spec in files().items():
        path = directory / name
        require(path.stat().st_size == spec["size"], name)
        with path.open("rb") as f:
            if full:
                require(hashlib.file_digest(f, "sha256").hexdigest() == spec["sha256"], name)
                f.seek(0)
            staged[name] = digest(f.read(32 * 2880))
    return dict(
        count=len(staged),
        bytes=sum(s["size"] for s in files().values()),
        manifest=INDEX,
        prefixes=digest(canonical(staged)),
    )


def download(directory):
    directory.mkdir(exist_ok=True, parents=True)
    for name, r in files().items():
        dest = directory / name
        if dest.exists():
            continue
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            target = Path(tmp) / name
            if r["group"] == "sdss":
                with redirect_stdout(sys.stderr):
                    fetch(f"dr16/eboss/qso/DR16Q/{name}", r["size"], Path(tmp))
            else:
                if r["group"] == "legacy":
                    rel = "9.1-photo-z/" if name.endswith("-pz.fits") else "9.0/"
                    url = LEGACY + rel + name
                else:
                    mission = "JWST" if r["group"] == "jwst" else "HST"
                    url = MAST + mission + "/product/" + name
                subprocess.run(
                    [
                        "curl",
                        "-fsSL",
                        "--proto",
                        "=https",
                        "--connect-timeout",
                        "20",
                        "--max-time",
                        "900",
                        "--retry",
                        "3",
                        "--max-filesize",
                        str(r["size"]),
                        "-o",
                        str(target),
                        url,
                    ],
                    check=True,
                )
            with target.open("rb") as f:
                require(
                    hashlib.file_digest(f, "sha256").hexdigest() == r["sha256"], f"changed {name}"
                )
            target.replace(dest)


def rows(data, start):
    result = []
    for pos in range(start, min(len(data), start + 16 * 2880), 80):
        card = data[pos : pos + 80].decode("ascii")
        if card == "END".ljust(80):
            end = (pos // 2880 + 1) * 2880
            require(data[pos + 80 : end] == b" " * (end - pos - 80), "padding")
            return result, end
        if card.startswith("CONTINUE"):
            require(result and result[-1][1].rstrip().endswith("&'"), "continuation")
            result[-1][1] += card
        else:
            result.append([card[:8].rstrip(), card])
    raise ValueError("missing END")


def get(fields, name, cast=str):
    (row,) = (s for k, s in fields if k == name)
    require(row[8:10] == "= ", "ordinary key")
    value = row[10:].lstrip()
    if cast is str:
        require(value.startswith("'"), name)
        return value[1 : value.index("'", 1)].rstrip()
    return cast(value.split("/", 1)[0].strip())


def header_info(pair):
    primary, ext = pair
    require(get(primary, "NAXIS", int) == 0 and primary[3][0] == "EXTEND", "nonempty primary")
    binary = get(ext, "XTENSION") == "BINTABLE"
    expected = ([["EXTEND", True, "T"]], [["XTENSION", "BINTABLE", "'BINTABLE'"]] if binary else [])
    return [
        dict(cards=len(group), raw=digest(canonical(group)), parsed=values)
        for group, values in zip(pair, expected, strict=True)
    ]


def members(data, start, h):
    require(get(h, "NAXIS2", int) == 5 and get(h, "NAXIS1", int) == 29, "association format")
    for i, fmt in enumerate(("14A", "14A", "L"), 1):
        require(get(h, f"TFORM{i}") == fmt, "association width")
    for i in range(5):
        row = data[start + i * 29 : start + (i + 1) * 29]
        kind = row[14:28].rstrip(b"\0 ").decode("ascii")
        require(kind == ("PROD-FP" if i == 4 else "EXP-FP") and row[28:] == b"T", "member")
        if kind == "EXP-FP":
            yield row[:14].rstrip(b"\0 ").decode("ascii")


def oracle(directory, *, full=True):
    inputs = identity(directory, full=full)
    info = {}
    pairs = {}
    hst = []
    for name in files():
        with (directory / name).open("rb") as f:
            data = f.read(32 * 2880)
        p, end = rows(data, 0)
        e, body = rows(data, end)
        pairs[name] = (p, e)
        info[name] = {"headers": header_info((p, e)), "header_bytes": body}
        if name in names("cos"):
            hst.extend(members(data, body, e))
    output = {task: [info[n]["headers"] for n in names(task)] for task in CASES}
    output["cos"] = []
    require([m.lower() + "_rawtag_a.fits" for m in hst] == list(names("hst")), "members")
    for member in hst:
        p, e = pairs[member.lower() + "_rawtag_a.fits"]
        output["cos"].append(
            [
                get(p, "ASN_ID"),
                member,
                get(e, "EXPTIME", float),
                get(p, "CENWAVE", int),
                get(p, "FPPOS", int),
            ]
        )
    output["schema"] = []
    for name in names("schema"):
        _, e = pairs[name]
        n = get(e, "TFIELDS", int)
        columns = [[get(e, f"TTYPE{i}"), get(e, f"TFORM{i}")] for i in range(1, n + 1)]
        output["schema"].append([get(e, "NAXIS2", int), get(e, "NAXIS1", int), columns])
    return dict(
        inputs=inputs, answer=output, header_bytes={n: v["header_bytes"] for n, v in info.items()}
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        download(args.directory)
    print(json.dumps(oracle(args.directory), sort_keys=True, indent=2))
