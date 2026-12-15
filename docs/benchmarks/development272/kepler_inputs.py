"""Check the saved query and fetch missing Kepler-69 light curves from MAST."""

import hashlib
import json
import subprocess
from pathlib import Path
from urllib.parse import quote

PARENT = Path(__file__).resolve().parents[1]
TABLE = "kepler69-query209/search-table.ecsv"
BASE = "mast:KEPLER/url/missions/kepler/lightcurves/0086/008692861/"
URL = "https://mast.stsci.edu/api/v0.1/Download/file?uri="


def get_inputs(folder):
    items = json.loads((PARENT / "development215/notebook/data.json").read_bytes())
    if len(items) != 18 or TABLE not in items:
        raise ValueError("expected the saved search and 17 FITS products")
    for file, sha in items.items():
        target = folder / file
        if not target.resolve().is_relative_to(folder.resolve()):
            raise ValueError("invalid data path")
        if not target.is_file() and file != TABLE:
            if not target.name.startswith("kplr008692861-") or target.suffix != ".fits":
                raise ValueError("unexpected Kepler product")
            print("Downloading", target.name, flush=True)
            data = subprocess.check_output(
                [
                    "curl",
                    "-fLsS",
                    "--max-time",
                    "90",
                    "--max-filesize",
                    "1048576",
                    URL + quote(BASE + target.name, safe=""),
                ]
            )
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError(f"changed product from MAST at {target.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(data)
        if hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            raise ValueError(f"input checksum mismatch at {file}")
    print("Verified the saved MAST query and 17 Kepler-69 FITS products")


if __name__ == "__main__":
    get_inputs(PARENT / "development209/raw")
