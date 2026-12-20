"""Acquire 56 pinned FITS files and derive their summary rows without Astropy."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from docs.benchmarks.development272.kepler_inputs import BASE as KEPLER
from docs.benchmarks.development272.kepler_inputs import URL as MAST
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development370 import inputs as original

HERE = Path(__file__).resolve().parent
EXTRA = "57941df62775e2e861f7f891078a2dd478bab9446b4d04bf66c8235677d1fee2"
TESS = "https://stpubdata.s3.amazonaws.com/tess/public/ffi/s0001/2018/206/4-3/"
COUNTS = {"hst": 10, "jwst": 15, "kepler": 17, "tess": 10, "legacy": 2, "sdss": 2}
HDUS = {"hst": 28, "jwst": 105, "kepler": 51, "tess": 30, "legacy": 4, "sdss": 4}
BLOCK = 2880
PIXELS = {8: "uint8", 16: "int16", 32: "int32", 64: "int64", -32: "float32", -64: "float64"}


def files():
    path = HERE / "extra.json"
    require(sha(path) == EXTRA, "archive index")
    items = original.files()
    for info in items.values():
        if info["group"] == "list":
            info["group"] = "hst"
    for name, spec in json.loads(path.read_bytes()).items():
        require(name not in items and re.fullmatch(r"[\w-]+\.fits", name), "extra file")
        require(re.fullmatch("[0-9a-f]{64}", spec["sha256"]) and spec["size"] % BLOCK == 0, name)
        require(spec["group"] in {"kepler", "tess"}, name)
        items[name] = spec
    require(len(items) == 56 and sum(s["size"] for s in items.values()) == 5631621120, "archive")
    for k, n in COUNTS.items():
        require(sum(s["group"] == k for s in items.values()) == n, k)
    return dict(sorted(items.items()))


def names(group):
    require(group in COUNTS or group == "all", "group")
    return tuple(n for n, spec in files().items() if group == "all" or spec["group"] == group)


def download(directory):
    original.download(directory)
    for name, spec in files().items():
        dest = directory / name
        if spec["group"] not in {"kepler", "tess"} or dest.exists():
            continue
        url = TESS + name if spec["group"] == "tess" else MAST + quote(KEPLER + name, safe="")
        with TemporaryDirectory(dir=directory) as d:
            tmp = Path(d) / name
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--retry",
                    "3",
                    "--connect-timeout",
                    "20",
                    "--max-time",
                    "240",
                    "--max-filesize",
                    str(spec["size"]),
                    "-o",
                    str(tmp),
                    url,
                ],
                check=True,
            )
            require(sha(tmp) == spec["sha256"], name)
            dest.hardlink_to(tmp)


def decode(cards, i):
    """The selected data have unique literal values for the fields used here."""

    def get(name, cast=int):
        return original.get(cards, name, cast)

    keys = [k for k, _ in cards]
    count = len(cards)  # original.rows already joins CONTINUE cards.
    require("HIERARCH" not in keys and "ZIMAGE" not in keys, "ordinary header")
    name = get("EXTNAME", str) if "EXTNAME" in keys else ("PRIMARY" if i == 0 else "")
    version = get("EXTVER") if "EXTVER" in keys else 1
    extension = get("XTENSION", str) if i else "PRIMARY"
    cls = {"PRIMARY": "PrimaryHDU", "IMAGE": "ImageHDU", "BINTABLE": "BinTableHDU"}[extension]
    require(not i or (get("GCOUNT") == 1 and get("PCOUNT") == 0), "ordinary HDU")
    pixel = get("BITPIX")
    axes = [get(f"NAXIS{j + 1}") for j in range(get("NAXIS"))]
    data = abs(pixel) // 8 if axes else 0
    for dimension in axes:
        data *= dimension
    if extension == "BINTABLE":
        require(len(axes) == 2 and pixel == 8, "table")
        cols = get("TFIELDS")
        dims = f"{axes[1]}R x {cols}C"
        fmt = "[" + ", ".join(get(f"TFORM{j + 1}", str) for j in range(cols)) + "]"
    else:
        dims = tuple(axes)
        fmt = PIXELS[pixel] if axes else ""
        if "BZERO" in keys:
            require(get("BZERO") == 2**31 and get("BSCALE") == 1 and pixel == 32, "unsigned flags")
            fmt += " (rescales to uint32)"
    return (i, name, version, cls, count, dims, fmt, ""), data


def observe(directory, *, full=False):
    """Read the padded blocks, following declared HDU boundaries to EOF."""
    answers = {}
    headers = {}
    seen = 0
    for name, spec in files().items():
        path = directory / name
        size = path.stat().st_size
        require(size == spec["size"], name)
        result = answers[name] = []
        blocks = headers[name] = []
        with path.open("rb") as stream:
            if full:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == spec["sha256"], name)
            offset = 0
            while offset < size:
                stream.seek(offset)
                raw = stream.read(16 * BLOCK)
                cards, used = original.rows(raw, 0)
                row, payload = decode(cards, len(result))
                result.append(row)
                blocks.append((offset, digest(raw[:used])))
                seen += used
                offset += used + ((payload + BLOCK - 1) // BLOCK) * BLOCK
            require(offset == size, name)
    for group, n in HDUS.items():
        require(sum(len(answers[p]) for p in names(group)) == n, group)
    return dict(
        inputs=dict(
            count=56,
            bytes=5631621120,
            manifest=original.INDEX,
            extra=EXTRA,
            headers=digest(canonical(headers)),
            header_bytes=seen,
            hdus=sum(HDUS.values()),
        ),
        rows=answers,
    )


def text(rows):
    """Reconstruct the complete report including newlines and trailing spaces."""
    lines = []
    for path, entries in rows.items():
        lines.append(f"Filename: {path}")
        lines.append("No.    Name      Ver    Type      Cards   Dimensions   Format")
        for i, name, ver, kind, count, dims, fmt, extra in entries:
            shape = dims if isinstance(dims, str) else str(tuple(dims))
            lines.append(
                "  ".join((str(i).rjust(3), name.ljust(10), str(ver).rjust(3)))
                + " "
                + kind.ljust(11)
                + "  "
                + str(count).rjust(5)
                + "   "
                + shape
                + "   "
                + fmt
                + "   "
                + extra
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        download(args.directory)
    print(json.dumps(observe(args.directory, full=True), sort_keys=True, indent=2))
