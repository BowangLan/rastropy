"""Select light curves from Gaia DR2 without testing for variability or period."""

import argparse
import csv
import hashlib
import io
import json
import lzma
import math
import subprocess
from collections import Counter
from pathlib import Path

from docs.benchmarks.keller_sample.archive import URL, catalog, in_window

HERE = Path(__file__).resolve().parent
CATALOG = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
COLUMNS = ("Source", "RA_ICRS", "DE_ICRS", "pmRA", "pmDE", "Gmag", "Pwd")
QUERY = ("-source=J/MNRAS/482/4570/gaia2wd", "-out.max=600000", "-out=" + ",".join(COLUMNS))
FIELDS = (
    "expid",
    "hjd",
    "mjd",
    "mag",
    "magerr",
    "filtercode",
    "programid",
    "catflags",
    "exptime",
    "limitmag",
)
TOTAL = 486641
K = 64
SEED = 3842026
FINGERPRINT = "0ad4fc44d9f6881265d55ebe3c398c8bdc97b689b7e0eb367d79c89549ba3d6e"


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def download(url, file, limit, query=()):
    if not file.is_file():
        args = [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--max-time",
            "360",
            "--retry",
            "2",
            "--max-filesize",
            str(limit),
            "-G",
            url,
        ]
        for part in query:
            args += ["--data-urlencode", part]
        data = subprocess.check_output(args)
        with file.open("xb") as f:
            f.write(data)
    return file.read_bytes()


def priority(source):
    return sha(f"rastropy-selection-{SEED}:{source}".encode("ascii"))


def candidates(folder):
    data = download(CATALOG, folder / "catalog.tsv", 85_000_000, QUERY)
    lines = (line for line in io.BytesIO(data) if line.strip() and not line.startswith(b"#"))
    if tuple(next(lines).decode("ascii").strip().split("\t")) != COLUMNS:
        raise ValueError("columns")
    next(lines)
    if not next(lines).startswith(b"-----"):
        raise ValueError("missing table header")
    by_id = {}
    for line in lines:
        row = tuple(s.strip() for s in line.decode("ascii").rstrip("\n").split("\t"))
        key = int(row[0])
        if len(row) != len(COLUMNS) or key in by_id or not key > 0:
            raise ValueError("source identity")
        if not 0 <= float(row[1]) < 360 or not -90 <= float(row[2]) <= 90:
            raise ValueError("coordinates")
        by_id[key] = row
    if len(by_id) != TOTAL:
        raise ValueError(f"wrong Gaia catalogue size {len(by_id)}")
    h = hashlib.sha256()
    eligible = []
    for key in sorted(by_id):
        row = by_id[key]
        h.update(("\t".join(row) + "\n").encode("ascii"))
        if float(row[2]) > -30:
            eligible.append(key)
    eligible.sort(key=priority)
    if len(eligible) != 317155 or h.hexdigest() != FINGERPRINT:
        raise ValueError("the VizieR input has changed")
    return h.hexdigest(), [dict(zip(COLUMNS, by_id[key], strict=True)) for key in eligible]


def query(row):
    center = "+".join(row[k] for k in ("RA_ICRS", "DE_ICRS"))
    return f"{URL}?POS=CIRCLE+{center}+0.000277778&FORMAT=CSV&BAD_CATFLAGS_MASK=32768"


def near_known(candidate):
    """Exclude a 5-arcsecond circle around each of the 33 previously searched systems."""
    a, d = (math.radians(float(candidate[k])) for k in ("RA_ICRS", "DE_ICRS"))
    for star in catalog():
        x, y = (math.radians(float(star[k])) for k in ("ra_deg", "dec_deg"))
        s = math.sin((d - y) / 2) ** 2
        s += math.cos(d) * math.cos(y) * math.sin((a - x) / 2) ** 2
        if s <= math.sin(math.radians(5 / 3600) / 2) ** 2:
            return True
    return False


def later(r):
    return (
        58849 <= float(r["mjd"]) < 60310
        and int(r["programid"]) in (1, 2, 3)
        and r["filtercode"] in ("zg", "zr", "zi")
        and 0 <= int(r["catflags"]) < 32768
    )


def valid(r):
    numbers = ("mag", "magerr", "hjd", "mjd", "exptime", "limitmag")
    try:
        return (
            all(math.isfinite(float(r[k])) for k in numbers)
            and float(r["magerr"]) > 0
            and float(r["exptime"]) > 0
        )
    except (TypeError, ValueError):
        return False


def ordered(rows, match):
    return sorted((r for r in rows if match(r)), key=lambda r: (float(r["hjd"]), int(r["expid"])))


def status(rows, minimum=100):
    if len(rows) < minimum:
        return "too few"
    if not any(r["filtercode"] == "zr" for r in rows):
        return "no r band"
    if not all(map(valid, rows)):
        return "invalid photometry"
    if len({int(r["expid"]) for r in rows}) != len(rows):
        return "duplicate exposure"
    if not all(float(a["hjd"]) < float(b["hjd"]) for a, b in zip(rows, rows[1:], strict=False)):
        return "nonunique time"
    return "included"


def fetch(folder, r):
    file = folder / "inputs" / (r["Source"] + ".csv")
    raw = download(query(r), file, 8_000_000)
    if not raw.startswith(b"oid,expid,hjd,mjd,mag,magerr,"):
        raise ValueError(f"unexpected archive response for {file.name}: {raw[:200]!r}")
    return raw, list(csv.DictReader(io.StringIO(raw.decode("ascii"))))


def select(folder):
    (folder / "inputs").mkdir(exist_ok=True, parents=True)
    fingerprint, pool = candidates(folder)
    print("Gaia", fingerprint, len(pool), flush=True)
    selected = []
    manifest = []
    for rank, row in enumerate(pool):
        if len(selected) == K:
            break
        record = dict(rank=rank, gaia=row, priority=priority(row["Source"]))
        manifest.append(record)
        if near_known(row):
            record["status"] = "known position"
            continue
        raw, records = fetch(folder, row)
        epochs = ordered(records, in_window)
        result = status(epochs)
        record.update(
            query=query(row),
            sha256=sha(raw),
            returned=len(records),
            eligible=len(epochs),
            status=result,
        )
        if result == "included":
            record["index"] = len(selected)
            selected.append((row, epochs))
        print(rank, row["Source"], len(epochs), result, len(selected), flush=True)
    if len(selected) != K:
        raise ValueError("incomplete selection")
    return dict(catalog_sha256=fingerprint, pool=len(pool), draws=manifest), selected


def table(records):
    buffer = io.StringIO()
    w = csv.writer(buffer, lineterminator="\n")
    w.writerow(("Source", *FIELDS))
    for row, epochs in records:
        for e in epochs:
            w.writerow([row["Source"], *(e[k] for k in FIELDS)])
    return buffer.getvalue().encode("ascii")


def write_inputs(folder, output):
    report, selected = select(folder)
    output.mkdir(parents=True, exist_ok=True)
    print(Counter(d["status"] for d in report["draws"]))
    raw = table(selected)
    report["epochs_sha256"] = sha(raw)
    print(sha(raw), "epochs", raw.count(b"\n") - 1)
    later_records = []
    for row, _ in selected:
        _, records = fetch(folder, row)
        later_records.append((row, ordered(records, later)))
    future = table(later_records)
    report["later_sha256"] = sha(future)
    print(sha(future), "later", future.count(b"\n") - 1)
    for name, data in (("epochs", raw), ("later", future)):
        (output / (name + ".csv.xz")).write_bytes(lzma.compress(data))
    (output / "selection.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    opt = p.parse_args()
    write_inputs(opt.cache, opt.output)
