"""Fetch the pinned light curves and photon list without importing any archive code."""

import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.variability.neowise import FROZEN
from docs.benchmarks.variability.study import SHA
from examples import flare_recovery as flare
from examples import stellar_blocks as stars

SHA256 = {
    stars.ACIS: "79238667b05e10d8b4faf16a0efa6f37bfac1355b1ec9336e2af5690137dfe26",
    flare.LABELS: "6d22e628332aeb8fa6a81d0d5179d08d1b9b39b95478cf0cd85e915f14ba3816",
    flare.DATA: "804e7bac9afaf433fc4a7d9f0050810b58d4a4a0d639ba3744c7c45048b59d78",
    stars.filename(8692861): "26bc878a4c0378c43917f06396ca680d4935622f8a212b4ecccd10c20e6a34c7",
    stars.filename(9650712): "2c395e895dd9bc961894fac296b33d0b8a7309953c1f4425fb0901d8232a879a",
    stars.filename(9726699): "eec8b9305da2cd89df1d457a8bef50d1f391113affc046c3540aac1eb8c4cb7c",
    stars.filename(9832227): "543497f81de0aecc46b8e0b0e5e3123f6177ffdbaab7c8d4cf1b9f6c7eac6f21",
}
SHA256[FROZEN.name] = SHA
ORIGINS = (
    "https://heasarc.gsfc.nasa.gov/FTP/chandra/data/",
    "https://cxc.harvard.edu/cdaftp/",
)
GJ = "https://raw.githubusercontent.com/jradavenport/GJ1243-Flares/"
REVISION = "1732d4130daf663532596749d566d8f78be8f7b2"


def names(case):
    if case == "gj1243":
        return (flare.DATA, flare.LABELS)
    if case in stars.KICS:
        return (stars.filename(stars.KICS[case]),)
    if case == "xray":
        return (stars.ACIS,)
    if case == "wise":
        return (FROZEN.name,)
    require(case in ("noise", "excursion", "frequent"), "simulation")
    return ()


def urls(name):
    if name.startswith("kplr"):
        k = name[4:13]
        uri = f"mast:KEPLER/url/missions/kepler/lightcurves/{k[:4]}/{k}/{name}"
        return ["https://mast.stsci.edu/api/v0.1/Download/file?uri=" + quote(uri, safe="")]
    if name == stars.ACIS:
        return [base + "byobsid/3/953/primary/" + name for base in ORIGINS]
    require(name in (flare.DATA, flare.LABELS), "product")
    return [GJ + REVISION + "/data/" + name]


def download(folder, name):
    require(name in SHA256, "file")
    path = folder / name
    if not path.is_file():
        if name == FROZEN.name:
            data = FROZEN.read_bytes()
        else:
            for url in urls(name):
                result = subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "-fsSL",
                        "--max-time",
                        "180",
                        "--retry",
                        "2",
                        "--max-filesize",
                        "30000000",
                        url,
                    ],
                    stdout=subprocess.PIPE,
                )
                if result.returncode == 0:
                    data = result.stdout
                    break
            else:
                raise OSError(f"download failed for {name}")
        with path.open("xb") as out:
            out.write(data)
    require(sha(path) == SHA256[name], f"file hash {name}")


def check(folder, case):
    result = {}
    for name in names(case):
        result[name] = sha(folder / name)
        require(result[name] == SHA256[name], name)
    return result


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir(exist_ok=True, parents=True)
    requested = sys.argv[2:]
    products = sorted({p for c in requested for p in names(c)}) if requested else list(SHA256)
    for name in products:
        download(dest, name)
        print("Verified", name, flush=True)
