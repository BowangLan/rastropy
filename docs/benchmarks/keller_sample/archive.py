"""Fetch current IRSA ZTF light curves at the coordinates of Keller et al. (2022)."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = "https://irsa.ipac.caltech.edu/cgi-bin/ZTF/nph_light_curves"


def catalog():
    with (HERE / "targets.csv").open() as inp:
        entries = list(csv.DictReader(inp))
    if not (Counter(x["table"] for x in entries) == {"1": 18, "A3": 9, "A4": 6}):
        raise ValueError("target list")
    if not (all(re.fullmatch(r"[\w+\-]+", x["name"]) for x in entries)):
        raise ValueError("target list")
    if not (len({x["name"] for x in entries}) == 33):
        raise ValueError("target list")
    return entries


def query(row):
    a, d = row["ra_deg"], row["dec_deg"]
    return f"{URL}?POS=CIRCLE+{a}+{d}+0.000277778&FORMAT=CSV&BAD_CATFLAGS_MASK=32768"


def download(out):
    out.mkdir(exist_ok=True, parents=True)
    errors = []
    for row in catalog():
        name = row["name"]
        dest = out / (name + ".csv")
        if not dest.is_file():
            p = subprocess.run(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "-fsSL",
                    "--max-time",
                    "200",
                    "--retry",
                    "2",
                    "--max-filesize",
                    "6000000",
                    query(row),
                ],
                stdout=subprocess.PIPE,
            )
            if p.returncode or not p.stdout.startswith(b"oid,expid,hjd,mjd,mag,magerr,"):
                errors.append(name)
                print("Unavailable", name, p.returncode, p.stdout[:80], flush=True)
                continue
            with dest.open("xb") as f:
                f.write(p.stdout)
        data = dest.read_bytes()
        print(name, data.count(b"\n") - 1, hashlib.sha256(data).hexdigest(), flush=True)
    if errors:
        raise ValueError(f"Missing light curves for {errors}")


FIELDS = ("name", "expid", "hjd", "mjd", "mag", "magerr", "filtercode", "programid", "catflags")


def in_window(r):
    """DR3 observation dates and programs applied to current photometry."""
    date = float(r["mjd"])
    program = int(r["programid"])
    band = r["filtercode"]
    return (
        0 <= int(r["catflags"]) < 32768
        and 58194 <= date
        and (
            (program == 1 and band in ("zg", "zr") and date <= 58848)
            or (program in (2, 3) and band in ("zg", "zr", "zi") and date <= 58483)
        )
    )


def normalize(folder):

    buf = io.StringIO()
    output = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    output.writeheader()
    records = {}
    for target in catalog():
        name = target["name"]
        raw = (folder / (name + ".csv")).read_bytes()
        rows = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
        used = sorted(
            [r for r in rows if in_window(r)], key=lambda r: (float(r["hjd"]), int(r["expid"]))
        )
        if len({r["expid"] for r in used}) != len(used):
            raise ValueError(f"overlapping objects in the same exposure for {name}")
        for r in used:
            output.writerow({"name": name, **{k: r[k] for k in FIELDS[1:]}})
        records[name] = dict(
            query=query(target),
            sha256=hashlib.sha256(raw).hexdigest(),
            returned=len(rows),
            used=len(used),
            clear=sum(int(r["catflags"]) == 0 for r in used),
        )
    return buf.getvalue().encode("ascii"), records


def reproduce(dest):
    download(dest)
    buf, records = normalize(dest)
    published = json.loads((HERE / "provenance.json").read_bytes())
    if buf != (HERE / "epochs.csv").read_bytes():
        raise ValueError("current archive no longer reproduces these epochs")
    changed = [n for n in records if records[n] != published[n]]
    print("Changed responses outside the frozen extract", changed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path, help="cache directory for downloaded IRSA responses")
    reproduce(p.parse_args().dest)
