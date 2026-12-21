"""Compare target stability per host, keeping all unsuccessful splits visible."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.wise_split.analysis import SAME


def short(name):
    return (name[:5] + name[10:15]).replace("-", "−")


def arranged(keys):
    return sorted(keys, key=lambda q: (-q["random"], q["parent"]))


def color(row):
    return "hit" if row["both"] else "change" if row["both_high"] else "track"


def matrix(keys, results, s, mobile=False):
    title = "Which alerts survived both halves?"
    require(len({short(q["name"]) for q in keys}) == len(keys) == 16, "host labels")
    alt, early = s["alternate"]["both"], s["early"]["both"]
    repeat = s["random"]["both"]
    desc = (
        f"Of 16 hosts, {alt} repeated with alternating exposures and {early} with earlier "
        f"and later exposures. {sum(q['random'] == 32 for q in keys)} "
        "repeated on every random split. "
        + " ".join(f"{short(q['name'])} {q['random']} of 32." for q in arranged(keys))
    )
    width, height, x = (410, 806, 15) if mobile else (964, 819, 26)
    f = Figure(width, height, title, desc)
    end = width - x
    if mobile:
        f.text(x, 34, title, 19, 720)
        f.text(x, 65, "Same visit in both halves · 16 WISE hosts", 15, 540, "muted")
        f.text(x, 94, f"Alternating {alt}/16  ·  Earlier vs later {early}/16", 15, 700)
        f.text(
            x, 119, f"Random splits  ·  {repeat['min']}–{repeat['max']} alerts per split", 15, 650
        )
        a, t, b, z, cap = 141, 178, 204, end - 30, 160
        f.text(a, cap, "Alt.", 13, 620, "muted", "middle")
        f.text(t, cap, "Time", 13, 620, "muted", "middle")
        f.text((b + z) / 2, cap, "32 random splits", 13, 620, "muted", "middle")
    else:
        f.text(x, 44, title, 28, 740)
        f.text(
            x,
            79,
            "Each row is a WISE host. Both halves must select the original visit for review.",
            17,
            520,
            "muted",
        )
        f.text(
            x,
            115,
            f"Alternating {alt}/16    ·    Earlier vs later {early}/16    ·    "
            f"Random splits {repeat['min']}–{repeat['max']} of 16",
            19,
            690,
        )
        a, t, b, z, cap = 333, 441, 526, end - 56, 162
        f.text(213, cap, "Full", 15, 640, "muted", "middle")
        f.text(a, cap, "Alternating", 15, 640, "muted", "middle")
        f.text(t, cap, "Time", 15, 640, "muted", "middle")
        f.text((b + z) / 2, cap, "32 random splits in the same order", 15, 640, "muted", "middle")
    f.text(x, cap, "Host", 14 if mobile else 15, 640, "muted")
    f.line(x, cap + 10, end, cap + 10)
    pitch = (z - b) / 32
    for i, host in enumerate(arranged(keys)):
        y = cap + 32 + i * (29 if mobile else 31)
        rows = [r for r in results if r["parent"] == host["parent"]]
        require(
            len(rows) == 34 and all(r["both"] <= r["both_high"] for r in rows), "all split outcomes"
        )
        f.text(x, y + 5, short(host["name"]), 14 if mobile else 16, 590)
        if not mobile:
            f.dot(213, y, 6, "hit" if host["restricted"] == SAME else "track")
        for center, value in ((a, rows[0]), (t, rows[1])):
            f.dot(center, y, 6 if mobile else 7, color(value))
        for j, r in enumerate(rows[2:]):
            f.bar(b + j * pitch, y - 7, pitch - (0.8 if mobile else 2), 14, color(r), 1)
        f.text(end, y + 5, host["random"], 14 if mobile else 16, 710, "ink", "end")
    legend = (("hit", "Same visit"), ("change", "High, different choice"), ("track", "Miss"))
    if mobile:
        f.line(x, 645, end, 645)
        for (kind, name), pos in zip(legend, (x, 122, 337), strict=True):
            f.dot(pos + 5, 670, 5, kind)
            f.text(pos + 17, 675, name, 13, 580)
        f.text(x, 707, "Alt. splits alternate exposures. Time splits", 15, 500)
        f.text(x, 729, "earlier and later ones. Orange means the", 15, 500)
        f.text(x, 751, "visit was bright in W1 and W2 in both", 15, 500)
        f.text(x, 773, "halves but another choice took priority.", 15, 500)
    else:
        f.line(x, 682, end, 682)
        for (kind, name), pos in zip(legend, (x, 199, 467), strict=True):
            f.dot(pos + 6, 710, 6, kind)
            f.text(pos + 23, 715, name, 16, 620)
        f.text(
            x,
            750,
            "Full uses all exposures in visits with six or more. "
            "Time splits earlier and later exposures.",
            16,
        )
        f.text(
            x,
            778,
            "Orange means both bands were high on both sides but another visit or a run won.",
            16,
        )
        f.text(
            x,
            803,
            "The 32 splits reuse the same observations. A repeat does not establish a real flare.",
            15,
            510,
            "muted",
        )
    return f.svg()
