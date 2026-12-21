"""Two compact, screen-reader-labelled tables of matched CPU measurements."""

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure

LABELS = {"x86": "Linux x86-64", "arm": "Linux ARM64", "apple": "Apple Silicon"}
TITLES = {"blocks": "Bayesian Blocks", "eclipse": "Box least squares"}
STYLE = {"faster": "hit", "noisy": "muted", "slower": "change", "inconclusive": "ink"}
NOTE = "Noisy means the repeat checks failed. We withhold that ratio."


def label(item):
    status = item["status"]
    require((item["ratio"] is None) == (status == "noisy"), "withheld comparison")
    if status == "noisy":
        return "Noisy"
    if status == "inconclusive":
        return "Unclear"
    ratio = item["ratio"][0]
    return f"{ratio:.2f}×" if ratio < 100 else f"{ratio:.1f}×"


def grid(reports, method):
    result = []
    for host, (tag, *_) in c.base.HOSTS.items():
        for v, version in c.base.REFERENCE.items():
            data = [reports[c.stem(v, host, p)]["methods"][method] for p in c.base.PYTHONS]
            result.append((LABELS[tag], version, [x["summary"]["cpu"] for x in data]))
    return result


def panel(g, method, rows, x, y, mobile):
    win = sum(d["status"] == "faster" for _, _, row in rows for d in row)
    width = 384 if mobile else 470
    start = 155 if mobile else 185
    step = (width - start) / 3
    size = 14 if mobile else 16
    g.text(x, y, TITLES[method], 19 if mobile else 22, 710)
    g.text(x + width, y, f"{win}/18 faster", size, 680, "hit" if win else "muted", "end")
    g.text(x, y + 35, "System", size - 1, 610, "muted")
    g.text(x + start - 7, y + 35, "Astropy", size - 1, 610, "muted", "end")
    for j, py in enumerate(c.base.PYTHONS):
        g.text(x + start + (j + 0.5) * step, y + 35, py, size, 670, "muted", "middle")
    for i, (system, ref, row) in enumerate(rows):
        top = y + 46 + i * 36 + 9 * (i // 2)
        if i % 2 == 0:
            if i:
                g.line(x, top - 7, x + width, top - 7)
            g.text(x, top + 39, system, size - 1, 630)
        g.text(x + start - 7, top + 21, ref, size - 1, 480, "muted", "end")
        for j, result in enumerate(row):
            start_x = x + start + j * step
            kind = STYLE[result["status"]]
            g.items.append('<g fill-opacity=".094">')
            g.bar(start_x + 2, top, step - 4, 32, kind, radius=6)
            g.items.append("</g>")
            g.text(start_x + step / 2, top + 21, label(result), size, 670, kind, "middle")


def figure(reports, *, mobile=False):
    require(len(reports) == 18, "complete matrix")
    data = {m: grid(reports, m) for m in TITLES}
    details = []
    for method, rows in data.items():
        details.append(TITLES[method] + ".")
        for host, ref, row in rows:
            cells = ", ".join(
                f"Python {py} {label(d)}" for py, d in zip(c.base.PYTHONS, row, strict=True)
            )
            details.append(f"{host}, Astropy {ref}, {cells}.")
    g = Figure(
        416 if mobile else 1024,
        756 if mobile else 444,
        "Astropy CPU time divided by Rastropy CPU time on 897 ZTF observations",
        NOTE + " " + " ".join(details),
    )
    left = 16 if mobile else 26
    g.text(left, 37, "Astropy vs. Rastropy", 24 if mobile else 27, 740)
    if mobile:
        g.text(left, 62, "Median CPU speedup by Python version", 15, 500, "muted")
        g.text(left, 727, "897 ZTF observations of J1637+4917", 14, 620)
        g.text(left, 747, "Noisy repeats mean we withhold the ratio.", 14, 460, "muted")
    else:
        g.text(998, 36, "897 ZTF observations of J1637+4917", 17, 570, "muted", "end")
        g.text(left, 66, "Median paired CPU speedup by Python version", 17, 510, "muted")
        g.text(left, 423, NOTE, 16, 520, "muted")
        g.text(998, 423, "Larger is faster", 16, 680, "hit", "end")
        g.line(512, 87, 512, 386)
    panel(g, "blocks", data["blocks"], left, 102, mobile)
    panel(g, "eclipse", data["eclipse"], left if mobile else 528, 422 if mobile else 102, mobile)
    return g.svg().encode()
