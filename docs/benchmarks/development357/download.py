"""Fetch a large survey file in bounded ranges. run.py checks its full SHA-256."""

import argparse
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CHUNK = 64 * 1024**2
HOSTS = ("dev-mirror.sdss.org", "data.sdss.org")


def part(path, start, end, dest):
    """Fetch [start, end) to a private scratch directory."""
    target = dest / f"block-{start}"
    count = end - start
    for host in HOSTS:
        result = subprocess.run(
            [
                "curl",
                "--proto",
                "=https",
                "-fsSL",
                "--retry",
                "2",
                "--connect-timeout",
                "15",
                "--max-time",
                "240",
                "--speed-limit",
                "65536",
                "--speed-time",
                "60",
                "--range",
                f"{start}-{end - 1}",
                "--max-filesize",
                str(count),
                "-o",
                str(target),
                "-w",
                "%{http_code}",
                f"https://{host}/sas/{path}",
            ],
            capture_output=True,
            text=True,
        )
        if (
            result.returncode == 0
            and result.stdout == "206"
            and target.is_file()
            and target.stat().st_size == count
        ):
            return target
        print(
            f"{host} bytes {start}-{end - 1}, HTTP {result.stdout}, "
            f"curl {result.returncode} {result.stderr}",
            flush=True,
        )
        target.unlink(missing_ok=True)
    raise OSError(f"All SDSS mirrors failed for bytes {start}-{end - 1}")


def fetch(path, size, out):
    if size <= 0 or "/" not in path or not path.endswith(".fits"):
        raise ValueError("Expected an SDSS FITS path and positive byte count")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        directory = Path(tmp)
        combined = directory / "full"

        def get(start):
            return part(path, start, min(start + CHUNK, size), directory)

        with ThreadPoolExecutor(max_workers=4) as pool, combined.open("xb") as output:
            for block in pool.map(get, range(0, size, CHUNK)):
                with block.open("rb") as fh:
                    shutil.copyfileobj(fh, output, 1024**2)
                block.unlink()
                print(f"Received {output.tell():,} of {size:,} bytes", flush=True)
        if combined.stat().st_size != size:
            raise OSError("Unexpected file size")
        combined.rename(out / Path(path).name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("size", type=int)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    fetch(args.path, args.size, args.out)
