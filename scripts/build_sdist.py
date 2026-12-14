"""Build a source distribution from the library files, excluding large replay archives."""

import argparse
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sources():
    names = (
        "Cargo.toml",
        "Cargo.lock",
        "build.rs",
        "pyproject.toml",
        "uv.lock",
        "LICENSE",
        "README.md",
        "src/rastropy/THIRD_PARTY_NOTICES.txt",
    )
    required = {Path(name) for name in names}
    for pattern in ("rust/**/*.rs", "src/rastropy/**/*.py"):
        required.update(path.relative_to(ROOT) for path in ROOT.glob(pattern))
    return sorted(required)


def verify(archive):
    expected = {path.as_posix() for path in sources()}
    with tarfile.open(archive) as tar:
        prefix = archive.name.removesuffix(".tar.gz") + "/"
        seen = set()
        for entry in tar:
            if entry.isdir():
                continue
            name = entry.name.removeprefix(prefix)
            if name == entry.name or not entry.isfile() or name in seen:
                raise ValueError(f"Unexpected member {entry.name}")
            seen.add(name)
            if name == "PKG-INFO":
                continue
            if name not in expected:
                raise ValueError(f"Unexpected source {name}")
            actual = tar.extractfile(entry).read()
            original = (ROOT / name).read_bytes()
            if name == "Cargo.toml":
                # Maturin may add the README path inferred from pyproject.toml.
                actual = tomllib.loads(actual.decode())
                original = tomllib.loads(original.decode())
                if (
                    "readme" not in original["package"]
                    and actual["package"].get("readme") == "README.md"
                ):
                    del actual["package"]["readme"]
            if actual != original:
                raise ValueError(f"Changed source {name}")
        if seen != expected | {"PKG-INFO"}:
            raise ValueError(f"Missing sources {(expected | {'PKG-INFO'}) - seen}")


def build(output):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for path in sources():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, root / path)
        subprocess.run(
            ["uv", "build", "--sdist", "--no-build-isolation", "--python", sys.executable],
            cwd=root,
            check=True,
        )
        (archive,) = (root / "dist").glob("*.tar.gz")
        verify(archive)
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(archive, output / archive.name)
        print(f"Verified {len(sources())} source files in {output / archive.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        build(args.out_dir)
