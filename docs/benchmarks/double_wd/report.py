"""Write the published tables and charts, or confirm that they match the journals."""

import argparse
import csv
import io

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.double_wd import analysis as a
from docs.benchmarks.double_wd import protocol, verify
from docs.benchmarks.figures import Figure

LABELS = {"standard": "0.004–0.1 days", "extended": "0.004–0.2 days"}


def table(records):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return out.getvalue()


def visits(records):
    out = []
    for r in records:
        for arm, v in sorted(r["visits"].items(), key=lambda x: x[1]["order"]):
            rec = dict(
                star=r["science"]["star"],
                through=r["science"]["through"],
                order=v["order"],
                arm=arm,
            )
            for clock, costs in v["costs"].items():
                rec.update({f"{part}_{clock}": n for part, n in costs.items()})
            out.append(rec | {"rss_kib": v["rss_kib"], "cpu": r["host"]["model"]})
    require(len(out) == 56, "all processes")
    return table(out)


def ratios(times):
    out = []
    for (year, design, clock), t in times.items():
        row = dict(
            through=year,
            range=design,
            clock=clock,
            astropy_seconds=t["stock"],
            rastropy_seconds=t["rust"],
            decision=t["decision"],
        )
        for name, values in (("speedup", t["ratio"]), *t["checks"].items()):
            row.update(zip((name, name + "_lower", name + "_upper"), values, strict=True))
        out.append(row)
    return table(out)


def status(row):
    if row["match"]:
        return "match"
    return "half" if row["harmonic"] == "half" else "miss"


def chart(rows, times, *, mobile=False):
    found = {(r["name"], r["through"]): status(r) for r in rows if r["range"] == "extended"}
    for r in rows:
        require(status(r) == found[r["name"], r["through"]], "the wider range changes an answer")
    n = {
        (year, kind): sum(found[s, year] == kind for s in protocol.STARS)
        for year in protocol.YEARS
        for kind in ("match", "half", "miss")
    }
    costs = [
        (year, name, key, times[year, "extended", "cpu"][key] / 60)
        for year in protocol.YEARS
        for name, key in (("Astropy", "stock"), ("Rastropy", "rust"))
    ]
    w, h, x = (410, 672, 19) if mobile else (974, 640, 30)
    right = w - x
    title = "Do more observations help?"
    alt = (
        "Seven known double white dwarfs. "
        + " ".join(
            f"With data through {y}, {n[y, 'match']} first peaks matched the published period, "
            f"{n[y, 'half']} matched half of it and {n[y, 'miss']} did neither."
            for y in protocol.YEARS
        )
        + " CPU minutes over 0.004–0.2 days: "
        + ", ".join(f"{name} through {y} {v:.1f}" for y, name, _, v in costs)
        + "."
    )
    f = Figure(w, h, title, alt)
    f.text(x, 36 if mobile else 45, title, 20 if mobile else 29, 730)
    f.text(
        x,
        63 if mobile else 76,
        "Seven known double white dwarfs in ZTF" + ("" if mobile else "  ·  Depth SNR"),
        15 if mobile else 18,
        500,
        "muted",
    )
    cols = (232, 340) if mobile else (440, 720)
    size = 15 if mobile else 18
    top = 98 if mobile else 118
    for cx, year in zip(cols, protocol.YEARS, strict=True):
        f.text(
            cx, top, f"To {year}" if mobile else f"Data through {year}", size, 690, "ink", "middle"
        )
    pitch = 31 if mobile else 34
    y = top + pitch
    for star in protocol.STARS:
        f.text(x, y, star, size, 620)
        for cx, year in zip(cols, protocol.YEARS, strict=True):
            kind = found[star, year]
            text, style = {
                "match": ("Match", "hit"),
                "half": ("Half", "change"),
                "miss": ("Miss", "muted"),
            }[kind]
            if kind == "match":
                f.dot(cx - 36, y - 5, 7, "hit")
            elif kind == "half":
                f.bar(cx - 43, y - 12, 7, 14, "change", 1)
            else:
                f.line(cx - 43, y - 5, cx - 29, y - 5, "stem")
            f.text(cx - 18, y, text, size, 640, style)
        y += pitch
    f.line(x, y - 12, right, y - 12)
    y += 16
    if mobile:
        f.text(x, y, "Match: first peak at the published period.", 14, 500, "muted")
        f.text(x, y + 22, "Half: at half of it, as with two similar eclipses.", 14, 500, "muted")
        y += 62
    else:
        f.text(
            x,
            y,
            "Match is the published period. Half is half of it, as when both eclipses look alike.",
            16,
            500,
            "muted",
        )
        y += 43
    f.text(x, y, "CPU minutes to search all seven", 17 if mobile else 20, 700)
    y += 30 if mobile else 33
    longest = max(v for *_, v in costs)
    for year, name, key, v in costs:
        label = f"{name}, through {year}"
        if mobile:
            f.text(x, y, label, 15, 620, key)
            f.text(right, y, f"{v:.1f}", 15, 700, "ink", "end")
            f.bar(x, y + 8, (right - x), 14, "track", 3)
            f.bar(x, y + 8, (right - x) * v / longest, 14, key, 3)
            y += 47
        else:
            f.text(x, y, label, 17, 620, key)
            start, end = 290, right - 78
            f.bar(start, y - 15, end - start, 19, "track", 4)
            f.bar(start, y - 15, (end - start) * v / longest, 19, key, 4)
            f.text(right, y, f"{v:.1f}", 18, 700, "ink", "end")
            y += 33
    note = "Periods from 0.004 to 0.2 days. One CPU per process."
    f.text(x, h - 20, note, 14 if mobile else 16, 490, "muted")
    return f.svg()


def artifacts(records, rows=None, times=None):
    rows = rows or a.score(records)
    times = times or a.timing(records)
    return {
        "fits.csv": table(rows),
        "visits.csv": visits(records),
        "speedups.csv": ratios(times),
        "recovery.svg": chart(rows, times),
        "recovery-mobile.svg": chart(rows, times, mobile=True),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for name, text in artifacts(verify.load()).items():
        path = protocol.HERE / name
        if args.check:
            require(path.read_bytes() == text.encode(), f"regenerate {name}")
        else:
            path.write_bytes(text.encode())
        print(name)
