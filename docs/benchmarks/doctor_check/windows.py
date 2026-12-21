"""A folded-time diagram of every mask change on the two J1637 grids."""

import argparse

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.doctor_check import phase_data
from docs.benchmarks.doctor_check.catalog import HERE
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.figures import Figure


def count(t, bits):
    return sum(b & 6 == bits for _, _, b in t["points"])


def diagram(t, mobile=False):
    """Each lane has the same linear scale, with the first observation at second zero."""
    common = count(t, 6)
    shift = abs(t["arm"]["center"] - t["x86"]["center"])
    title = f"A shift of {shift:.2f} seconds moves {t['changed']} points across the edges"
    desc = (
        f"Both fits used {t['fitted']} observations. The two windows each span 43.2 seconds "
        f"and share {common} observations. {count(t, 2)} more fell in the x86 window alone "
        f"and {count(t, 4)} in the ARM window alone. This period did not win the search."
    )
    width, height, pad = (410, 460, 18) if mobile else (950, 391, 30)
    f = Figure(width, height, title, desc)
    right = width - pad
    if mobile:
        f.text(pad, 34, f"A shift of {shift:.2f} seconds moves", 21, 730)
        f.text(pad, 61, f"{t['changed']} points across the edges", 21, 730)
        f.text(pad, 90, "ZTF J1637+4917  ·  Short grid  ·  Trial 8,002", 15, 530, "muted")
        top = 155
    else:
        f.text(pad, 45, title, 26, 730)
        f.text(
            pad,
            80,
            "ZTF J1637+4917  ·  Short grid, trial 8,002  ·  Both fits used the same "
            "48 measurements",
            18,
            510,
            "muted",
        )
        top = 146
    x0, x1 = pad + 2, right - 2

    def pos(s):
        return x0 + (s + 12) * (x1 - x0) / 64

    for tick in range(-10, 51, 10):
        x = pos(tick)
        f.line(x, top - 11, x, top + 26)
        f.line(x, top + 83, x, top + 119)
        f.text(
            x, top + 144, str(tick).replace("-", "−"), 14 if mobile else 17, 550, "muted", "middle"
        )
    for j, (key, name, bit, kind) in enumerate(
        (("x86", "x86-64", 2, "stock"), ("arm", "ARM64", 4, "hit"))
    ):
        y = top + 95 * j
        h = t[key]
        f.text(pad, y - 29, f"{name}  ·  {h['count']} inside", 16 if mobile else 20, 700, kind)
        f.text(
            right, y - 29, f"{count(t, bit)} only here", 15 if mobile else 18, 670, "change", "end"
        )
        f.bar(x0, y - 5, x1 - x0, 10, "track", 1)
        start = pos(h["center"] - 21.6)
        f.bar(start, y - 5, pos(43.2) - pos(0), 10, kind, 1)
        for _, s, b in t["points"]:
            if (b & 6) == 6:
                f.bar(pos(s) - 0.8, y - 10, 1.6, 20, "ink", 0)
        unique = sorted(s for _, s, b in t["points"] if b & 6 == bit)
        for index, s in enumerate(unique):
            f.bar(pos(s) - 0.8, y - 13, 1.6, 26, "change", 0)
            f.dot(pos(s), y + (14 if index % 2 else -14), 3.5 if mobile else 5, "change")
    f.text(
        width / 2, top + 171, "Folded time in seconds", 15 if mobile else 17, 560, "muted", "middle"
    )
    f.line(pad, top + 189, right, top + 189)
    if mobile:
        f.text(pad, top + 218, f"Both fits used the same {t['fitted']} observations.", 16, 620)
        f.text(pad, top + 242, f"{common} fall inside both 43.2 s windows.", 15, 500)
        f.text(pad, top + 268, "Dots mark observations in one window only.", 15, 550, "change")
        f.text(pad, top + 290, "Both libraries chose the same best period.", 15, 500, "muted")
    else:
        f.text(
            pad,
            top + 220,
            f"{common} exposures fall in both. Dots mark the {t['changed']} inside only one. "
            "This trial did not win.",
            17,
            550,
        )
    return f.svg()


def files():
    _, data = phase_data.load()
    example = data["trials"][0]
    require(
        (example["band"], example["trial"], example["fitted"]) == ("short", 8002, 48),
        "first example",
    )
    template = (HERE / "window_view.html").read_text()
    text = canonical(data).decode()
    require(template.count("__DATA__") == 1 and "<" not in text, "static data")
    return {
        "windows.svg": diagram(example),
        "windows-mobile.svg": diagram(example, True),
        "compare.html": template.replace("__DATA__", text),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    for name, content in files().items():
        dst = HERE / name
        if args.check:
            require(dst.read_bytes() == content.encode(), "regenerate " + name)
        else:
            dst.write_bytes(content.encode())
