"""Compare Astropy Bayesian Blocks sources and the BLS implementation on the three wheel targets."""

import argparse
import hashlib
import json
import struct
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
INDEX = HERE / "wheels.json"
BASE = "astropy/timeseries/periodograms/bls/"
SOURCES = (
    "astropy/stats/bayesian_blocks.py",
    BASE + "core.py",
    BASE + "methods.py",
    BASE + "_impl.pyx",
)
TARGETS = ("manylinux2014_x86_64", "manylinux2014_aarch64", "macosx_11_0_arm64")
VERSIONS = ("7.2.4", "8.0.3")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def elf_text(raw, target):
    """Select the one executable .text section from a little-endian 64-bit ELF."""
    require(raw[:6] == b"\x7fELF\x02\x01", "ELF format")
    (arch,) = struct.unpack_from("<H", raw, 18)
    require(arch == (62 if target.endswith("x86_64") else 183), "ELF machine")
    (table,) = struct.unpack_from("<Q", raw, 40)
    size, count, names = struct.unpack_from("<HHH", raw, 58)
    require(size == 64 and 0 < names < count and table + count * size <= len(raw), "ELF table")

    def section(index):
        name, _, flags, _, offset, length = struct.unpack_from("<IIQQQQ", raw, table + index * size)
        return name, flags, offset, length

    _, _, index, n = section(names)
    labels = raw[index : index + n]
    text = []
    for i in range(count):
        name, flags, start, length = section(i)
        if labels[name : name + 6] == b".text\0":
            require(flags & 4 and length > 0 and start + length <= len(raw), "executable text")
            text.append(raw[start : start + length])
    require(len(text) == 1, "ELF text section")
    return text[0]


def macho_text(raw):
    """Select __TEXT,__text in the single-architecture ARM64 Mach-O."""
    magic, machine, _, _, count, n = struct.unpack_from("<6I", raw)
    require(magic == 0xFEEDFACF and machine == 0x0100000C, "Mach-O header")
    pos = 32
    text = []
    for _ in range(count):
        command, size = struct.unpack_from("<II", raw, pos)
        require(size >= 8 and pos + size <= 32 + n <= len(raw), "Mach-O load command")
        if command == 0x19:
            (sections,) = struct.unpack_from("<I", raw, pos + 64)
            require(size == 72 + sections * 80, "Mach-O segment size")
            for i in range(sections):
                item = pos + 72 + 80 * i
                name, segment, _, length, start = struct.unpack_from("<16s16sQQI", raw, item)
                if name.rstrip(b"\0") == b"__text" and segment.rstrip(b"\0") == b"__TEXT":
                    require(length > 0 and start + length <= len(raw), "Mach-O code range")
                    text.append(raw[start : start + length])
        pos += size
    require(pos == 32 + n and len(text) == 1, "Mach-O text section")
    return text[0]


def inspect(path, target):
    with zipfile.ZipFile(path) as wheel:
        require(len(wheel.namelist()) == len(set(wheel.namelist())), "duplicate wheel member")
        binary = wheel.read(BASE + "_impl.abi3.so")
        code = macho_text(binary) if target.startswith("macosx") else elf_text(binary, target)
        sources = {p: wheel.read(p) for p in SOURCES}
        info = dict(
            sources={p: sha(sources[p]) for p in SOURCES},
            c_source=sha(wheel.read(BASE + "bls.c")),
            binary=sha(binary),
            text=sha(code),
            code_bytes=len(code),
        )
        return info, sources, code


def download(folder, item):
    path = folder / item["name"]
    require(path.parent == folder and path.suffix == ".whl", "filename")
    u = urlsplit(item["url"])
    require(
        u.scheme == "https"
        and u.netloc == "files.pythonhosted.org"
        and u.path.endswith("/" + item["name"]),
        "wheel source",
    )
    if not path.exists():
        with urllib.request.urlopen(item["url"], timeout=120) as r:
            raw = r.read(30_000_000)
        require(sha(raw) == item["sha256"], "download digest")
        with path.open("xb") as out:
            out.write(raw)
    require(sha(path.read_bytes()) == item["sha256"], "wheel digest")
    return path


def check(index):
    require(tuple(index) == VERSIONS, "versions")
    base, new = (index[v] for v in VERSIONS)
    values = list(base.values()) + list(new.values())
    require(all(tuple(r) == TARGETS for r in (base, new)), "platforms")
    for entry in values:
        require(entry["sources"] == values[0]["sources"], "Python or Cython sources")
        require(sorted(entry["sources"]) == sorted(SOURCES), "source files")
    for key in TARGETS:
        a, b = base[key], new[key]
        require(a["binary"] != b["binary"] and a["c_source"] != b["c_source"], "whole binaries")
        require(a["text"] == b["text"] and a["code_bytes"] == b["code_bytes"] > 0, "machine code")
    return values[0]["sources"]


def audit(folder):
    index = json.loads(INDEX.read_bytes())
    check(index)
    folder.mkdir(exist_ok=True, parents=True)
    reference = None
    sections = {}
    for version, targets in index.items():
        for target, expected in targets.items():
            path = download(folder, expected)
            require(path.name.startswith(f"astropy-{version}-cp311-abi3-{target}"), "wheel tag")
            actual, sources, code = inspect(path, target)
            require(all(expected[k] == value for k, value in actual.items()), "member fingerprint")
            if reference is None:
                reference = sources
            require(sources == reference, "source bytes")
            require(code == sections.setdefault(target, code), "code section bytes")
            print(version, target, actual["code_bytes"], actual["text"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path, help="download missing official Astropy wheels here")
    audit(cli.parse_args().cache)
