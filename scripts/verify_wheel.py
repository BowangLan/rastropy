"""Check a preview wheel against this revision and its native installation."""

import argparse
import base64
import csv
import hashlib
import importlib.metadata
import io
import platform
import sys
import tomllib
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = {
    ("Linux", "x86_64"): ("manylinux_2_28_x86_64", "x86_64-unknown-linux-gnu"),
    ("Linux", "aarch64"): ("manylinux_2_28_aarch64", "aarch64-unknown-linux-gnu"),
    ("Darwin", "arm64"): ("macosx_11_0_arm64", "aarch64-apple-darwin"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).digest()


def verify(path):
    package = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    version = package["version"]
    abi = f"cp{sys.version_info.major}{sys.version_info.minor}"
    key = (platform.system(), platform.machine())
    require(key in PLATFORMS, "unsupported host")
    wheel_platform, target = PLATFORMS[key]
    tag = f"{abi}-{abi}-{wheel_platform}"
    require(path.name == f"rastropy-{version}-{tag}.whl", "wrong interpreter or platform")
    info = f"rastropy-{version}.dist-info/"
    record = info + "RECORD"
    source = ROOT / "src"
    files = {p.relative_to(source).as_posix(): p for p in (source / "rastropy").rglob("*.py")}
    notice = "rastropy/THIRD_PARTY_NOTICES.txt"
    files[notice] = source / notice
    files[info + "licenses/LICENSE"] = ROOT / "LICENSE"
    data = set(files) | {
        info + name
        for name in (
            "METADATA",
            "WHEEL",
            "entry_points.txt",
            "sboms/rastropy-native.cyclonedx.json",
        )
    }
    with ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), "duplicate archive member")
        (native,) = [n for n in names if n.startswith("rastropy/_native.") and n.endswith(".so")]
        data.add(native)
        require(data | {record} == set(names), "unexpected wheel contents")
        rows = list(csv.reader(io.StringIO(archive.read(record).decode())))
        require({r[0] for r in rows} == set(names) and len(rows) == len(names), "RECORD entries")
        for name, digest, size in rows:
            if name == record:
                require(not size and not digest, "unexpected RECORD digest")
                continue
            raw = archive.read(name)
            expected = base64.urlsafe_b64encode(sha(raw)).rstrip(b"=").decode("ascii")
            require(size == str(len(raw)) and digest == "sha256=" + expected, f"digest {name}")
            if name in files:
                require(files[name].read_bytes() == raw, f"checkout differs for {name}")
        metadata = BytesParser().parsebytes(archive.read(info + "METADATA"))
        require(metadata["Name"] == "rastropy" and metadata["Version"] == version, "identity")
        require("timeseries" in metadata.get_all("Provides-Extra", []), "missing extra")
        # Maturin appends a line feed when serializing the metadata body.
        readme = (ROOT / "README.md").read_bytes()
        require(metadata.get_payload(decode=True) in (readme, readme + b"\n"), "readme")
        wheel = BytesParser().parsebytes(archive.read(info + "WHEEL"))
        require(wheel.get_all("Tag") == [tag], "unexpected ABI")
        require(wheel["Root-Is-Purelib"] == "false", "missing native package")
        from rastropy import _native

        installed = importlib.metadata.distribution("rastropy")
        root = Path(sys.prefix).resolve()
        for name in sorted(data):
            local = Path(installed.locate_file(name)).resolve()
            require(local.is_relative_to(root), f"outside virtual environment {name}")
            require(local.read_bytes() == archive.read(name), f"installation differs for {name}")
        require(Path(_native.__file__).samefile(installed.locate_file(native)), "wrong extension")
        build = _native.build_info()
        require(build["target"] == target, "wrong native architecture")
        require(
            build["profile"] == "release"
            and build["crate_version"] == version
            and not build["fast_math"]
            and not build["debug_assertions"],
            "expected the release profile",
        )
    scripts = [e for e in installed.entry_points if e.group == "console_scripts"]
    require(
        [(e.name, e.value) for e in scripts] == [("rastropy", "rastropy.__main__:main")],
        "console command",
    )
    print(f"{len(files)} sources and notices, {len(data)} installed files, {tag}")
    print(f"{sha(path.read_bytes()).hex()}  {path.name}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    verify(p.parse_args().path)
