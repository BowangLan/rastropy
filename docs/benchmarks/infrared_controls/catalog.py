"""Select paired sky positions without reading a single exposure or fit."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import subprocess
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import require, sha

HERE = Path(__file__).resolve().parent
HOSTS = HERE.parent / "infrared_survey" / "hosts.csv"
INPUT = "8e01a6d3a92093945010805ba566dd64996317d92e6f08a8c31a9ea00f613ab8"
MIRRORS = {
    "idia": "https://vizier.idia.ac.za/viz-bin/asu-tsv",
    "cfa": "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv",
}
SOURCE = "J/A+A/644/A69/news"
DOI = "10.26093/cds/vizier.36440069"
NAME = re.compile(r"J\d{6}\.\d{2}[+-]\d{6}\.\d")
COLUMNS = "RAJ2000 DEJ2000 W1mag e_W1mag W2mag e_W2mag xgalProb PS1 AllWISE".split()
# The first 20-cone request was cut off in transit. Keep responses short
# and require every field below before accepting any rows from a batch.
GROUP = 6
# Requests starting at 264 and 594 returned truncated rows. Query
# each of these groups in pairs with the same aperture and centers.
SUBDIVIDE = {264, 594}
OFFSET = 100_000_000


class Host(NamedTuple):
    parent: int
    name: str
    ra: float
    dec: float


class Source(NamedTuple):
    name: str
    ps1: str
    ra: float
    dec: float
    w1: int
    e1: int
    w2: int
    e2: int
    probability: int

    def valid(self):
        return self.probability >= 90_000 and min(self.e1, self.e2) > 0


def hosts():
    require(sha(HOSTS) == INPUT, "published positions")
    with HOSTS.open(encoding="utf-8", newline="") as f:
        # Ignore catalog dates, selection fields and results.
        objects = [
            Host(int(d["ParentSamp"]), d["Name"], float(d["RAJ2000"]), float(d["DEJ2000"]))
            for d in csv.DictReader(f)
        ]
    require(len(objects) == len({s.parent for s in objects}) == 823, "hosts")
    require(objects == sorted(objects) and objects[-1].parent < OFFSET, "parent ID order")
    require(sum(bool(NAME.fullmatch(s.name)) for s in objects) == 676, "AllWISE names")
    return objects


def distance(a, b):
    """Great-circle distance in microarcseconds, including RA wrap."""
    d = math.radians(a.dec - b.dec)
    r = math.radians(a.ra - b.ra)
    u = math.cos(math.radians(a.dec)) * math.cos(math.radians(b.dec))
    h = math.sin(d / 2) ** 2 + u * math.sin(r / 2) ** 2
    return round(math.degrees(2 * math.asin(min(1.0, math.sqrt(h)))) * 3_600_000_000)


def cost(a, b):
    if not (a.valid() and b.valid()):
        return None
    for x, y in [(a.e1, b.e1), (a.e2, b.e2)]:
        if 2 * max(x, y) > 3 * min(x, y):
            return None
    u, v, r, s = a.w1 - b.w1, a.w2 - b.w2, a.e1 - b.e1, a.e2 - b.e2
    if abs(u) > 500 or abs(v) > 500 or abs(u - v) > 200:
        return None
    return u * u + v * v + 4 * (u - v) ** 2 + 25 * (r * r + s * s)


def rank(host, field, names, objects):
    matches = [s for s in field if s.name == host.name and distance(host, s) <= 2_000_000]
    if len(matches) != 1:
        return "identity", None, []
    source = matches[0]
    if not source.valid():
        return "quality", source, []
    counts = Counter(s.name for s in field)
    candidates = []
    for other in field:
        if counts[other.name] != 1 or other.name in names:
            continue
        score = cost(source, other)
        if score is None:
            continue
        sep = distance(host, other)
        if not 30_000_000 <= sep <= 600_000_000:
            continue
        if any(
            abs(other.dec - x.dec) < 0.003 and distance(x, other) <= 10_000_000 for x in objects
        ):
            continue
        candidates.append((score, sep, other))
    return ("available" if candidates else "no-neighbor"), source, sorted(candidates)


def choose(objects, fields):
    """Resolve overlapping fields once, in increasing published parent ID."""
    names = {s.name.removeprefix("WISEA ") for s in objects}
    used = set()
    matches, counts, pool = [], [], []
    require(objects == sorted(objects), "host order")
    for h in objects:
        row = dict(parent=h.parent, host=h.name, field=0, available=0, unused=0)
        if not NAME.fullmatch(h.name):
            counts.append(dict(**row, status="name"))
            continue
        field = fields[h.parent]
        status, source, candidates = rank(h, field, names, objects)
        remaining = [(a, b, s) for a, b, s in candidates if s.name not in used]
        row.update(field=len(field), available=len(candidates), unused=len(remaining))
        if source is not None:
            pool.append(dict(parent=h.parent, member="host", **source._asdict()))
        for _, _, s in candidates:
            pool.append(dict(parent=h.parent, member="option", **s._asdict()))
        if remaining:
            score, sep, control = remaining[0]
            status = "paired"
            used.add(control.name)
            matches.append(
                dict(
                    parent=h.parent,
                    host=h.name,
                    control=h.parent + OFFSET,
                    name=control.name,
                    ps1=control.ps1,
                    ra=f"{control.ra:.5f}",
                    dec=f"{control.dec:+.5f}",
                    distance_uas=sep,
                    cost=score,
                    **{f"host_{k}": source._asdict()[k] for k in Source._fields[4:]},
                    **{f"control_{k}": control._asdict()[k] for k in Source._fields[4:]},
                )
            )
        elif candidates:
            status = "reserved"
        counts.append(dict(**row, status=status))
    return counts, pool, matches


def request(rows, radius=10):
    return "\n".join(
        [
            f"-source={SOURCE}",
            "-out.max=unlimited",
            "-out=" + ",".join(COLUMNS),
            "-out.add=_q,_r",
            f"-c.rm={radius}",
            "-c.u=arcsec",
            "-c=<<====AstroqueryList",
            *(f"{s.ra:.8f}{s.dec:+.8f}" for s in rows),
            "====AstroqueryList",
            "",
        ]
    ).encode("ascii")


def fetch(rows, mirror):
    return subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--connect-timeout",
            "30",
            "--max-time",
            "900",
            "--max-filesize",
            "33554432",
            "--data-binary",
            "@-",
            MIRRORS[mirror],
        ],
        input=request(rows),
    )


def fixed(v, scale=1000):
    value = Decimal(v) * scale
    require(value.is_finite() and value == int(value), "catalog precision")
    return int(value)


def decode(raw, group, *, radius=10):
    """Require an identified, terminated VizieR response for every position."""
    text = raw.decode("utf-8")
    require(text.endswith("\n\n") and DOI in text and f"#Name: {SOURCE}\n" in text, "catalog")
    require(
        not re.search("truncat|overflow|#ERROR|#WARNING|QUERY_STATUS=ERROR", text, re.I),
        "VizieR status",
    )
    parts = text.split("\n#Constraint ")
    require(len(parts) == len(group) + 1, "position coverage")
    fields = {}
    for q, (h, part) in enumerate(zip(group, parts[1:], strict=True), 1):
        lines = part.splitlines()
        require(lines[0].strip() == f"{h.ra:.8f}{h.dec:+.8f}", "center")
        table = [s for s in lines[1:] if s and not s.startswith("#")]
        require(table and table[0].split("\t") == ["_q", "_r", *COLUMNS], "catalog columns")
        require(table[1].split("\t")[1] == "arcmin", "angle unit")
        stars = []
        for line in table[3:]:
            number, sep, ra, dec, x, dx, y, dy, prob, ps1, name = map(str.strip, line.split("\t"))
            require(int(number) == q and NAME.fullmatch(name) and ps1.isdecimal(), "catalog ID")
            s = Source(
                name,
                ps1,
                float(ra),
                float(dec),
                fixed(x),
                fixed(dx),
                fixed(y),
                fixed(dy),
                fixed(prob, 100_000),
            )
            require(0 <= s.ra < 360 and -90 <= s.dec <= 90, "position")
            require(50_000 <= s.probability <= 100_000, "extragalactic probability")
            angle = distance(h, s) / 1e6
            require(angle <= 60 * radius + 0.02 and abs(float(sep) * 60 - angle) < 0.02, "angle")
            stars.append(s)
        require(0 < len(stars) < 50_000, "empty or oversized field")
        fields[h.parent] = sorted(stars)
    return fields


def batches(objects):
    targets = [s for s in objects if NAME.fullmatch(s.name)]
    for i in range(0, len(targets), GROUP):
        step = 2 if i in SUBDIVIDE else GROUP
        for j in range(i, min(i + GROUP, len(targets)), step):
            yield f"news{j:03d}.tsv", targets[j : j + step]


def csv_bytes(rows):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode("ascii")


def catalog(cache, download=False, mirror="idia"):
    objects, fields, inventory = hosts(), {}, []
    cache.mkdir(exist_ok=True, parents=True)
    for key, group in batches(objects):
        path = cache / key
        if download and not path.exists():
            print("Querying", key, mirror, len(group), flush=True)
            raw = fetch(group, mirror)
            # Store the actual response, including any failure, before validation.
            with path.open("xb") as f:
                f.write(raw)
        current = decode(path.read_bytes(), group)
        payload = json.dumps(current, sort_keys=True, separators=(",", ":")).encode()
        rows = sum(map(len, current.values()))
        inventory.append(
            dict(
                file=key,
                rows=rows,
                centers=len(group),
                request=hashlib.sha256(request(group)).hexdigest(),
                records=hashlib.sha256(payload).hexdigest(),
            )
        )
        fields.update(current)
        print(key, len(group), rows, flush=True)
    counts, pool, matches = choose(objects, fields)
    require(len(matches) == len({s["name"] for s in matches}) > 0, "matched sample")
    print(dict(Counter(r["status"] for r in counts)), len(pool), flush=True)
    return {
        "queries.json": (json.dumps(inventory, indent=2) + "\n").encode(),
        "selection.csv": csv_bytes(counts),
        "eligible.csv": csv_bytes(pool),
        "pairs.csv": csv_bytes(matches),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--download", action="store_true", help="query missing VizieR fields")
    parser.add_argument("--mirror", choices=tuple(MIRRORS), default="idia")
    parser.add_argument("--output", type=Path, help="write new files here instead of checking")
    args = parser.parse_args()
    products = catalog(args.cache, args.download, args.mirror)
    for name, raw in products.items():
        if args.output:
            args.output.mkdir(exist_ok=True)
            with (args.output / name).open("xb") as f:
                f.write(raw)
        else:
            require(raw == (HERE / name).read_bytes(), name)
