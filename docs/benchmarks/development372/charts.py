"""Compare FITS summaries with original Astropy and the earlier Rust card reader."""

import argparse
import json
import re
from html import escape
from xml.etree import ElementTree

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development372.analysis import LABELS, data
from docs.benchmarks.development372.study import HERE, MODES, TASKS

VIEW = {
    "overview": ("stock", ("save", "display_hst", "display_tess")),
    "printed": ("stock", tuple(t for t in TASKS if t.startswith("display_"))),
    "returned": ("stock", tuple(t for t in TASKS if t.startswith("rows_"))),
    "cards": ("prior", ("save", "display_hst", "display_tess")),
}


def show(ms):
    if ms >= 1000:
        return f"{ms / 1000:.3f} s"
    places = 3 if ms < 10 else 2
    return f"{ms:.{places}f} ms"


def speed(row, base, arm):
    if arm == base:
        return "Base"
    score = row["scores"][base + "-" + arm]
    return f"{score['paired'][0]:.2f}×" if score["stable"] else "—"


def svg(groups, base, small):
    choice = "Astropy" if base == "stock" else "Rust cards"
    arms = MODES if base == "stock" else MODES[1:]
    w, pad, step, head, margin = (360, 10, 29, 76, 49) if small else (900, 22, 30, 83, 52)
    x, span, clock = (141, 71, 286) if small else (216, 399, 727)
    section = margin + step * len(arms) + 10
    height = head + section * len(groups) + (53 if small else 41)
    size = 12 if small else 16
    title = (
        "Inside fits.info"
        if "save" in groups
        else "Printed summaries"
        if "display_hst" in groups
        else "Returned HDU rows"
    )
    right = w - pad
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{height}" '
        f'viewBox="0 0 {w} {height}" font-family="Arial, sans-serif" role="img">',
        f"<title>{title} · speed relative to {choice}</title>",
        "<desc>Elapsed time for a complete task. Shorter bars are faster. "
        "Compare within each task. Ratios are paired medians.</desc>",
        """<style>
text{fill:#152d45;font-variant-numeric:tabular-nums}
.bg{fill:#f7f9fc}.sub{fill:#4b6177}.rule{stroke:#d4deea}.track{fill:#e8edf4}
.stock{fill:#3c5d8d}.current{fill:#b21748}.prior{fill:#69409e}
@media(prefers-color-scheme:dark){
text{fill:#edf5ff}.bg{fill:#161e2b}.sub{fill:#c3d2e2}.rule{stroke:#3c5169}.track{fill:#2b3d53}
.stock{fill:#9dbef0}.current{fill:#ff91ae}.prior{fill:#d6afff}}
</style>""",
        f'<rect class="bg" x="0" y="0" width="{w}" height="{height}" rx="12"/>',
    ]

    def label(xx, y, text, pt=size, cls="", *, end=False, bold=False):
        anchor = "end" if end else "start"
        weight = 700 if bold else 400
        lines.append(
            f'<text x="{xx}" y="{y}" font-size="{pt}" class="{cls}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{escape(text)}</text>'
        )

    def rule(y):
        lines.append(f'<path class="rule" d="M {pad} {y} H {right}"/>')

    label(pad, 27, title, 17 if small else 22, bold=True)
    label(right, 27, f"vs. {choice}", 14 if small else 18, "sub", end=True, bold=True)
    subtitle = "Median time per task · shorter is faster"
    if not small:
        subtitle += " · Astropy 7.2.4 and Rastropy 0.13.0 · 48 paired rounds"
    label(pad, 51, subtitle, 13 if small else 16, "sub")
    for i, (task, row) in enumerate(groups.items()):
        top = head + i * section
        lines.append(f'<g id="{task}">')
        rule(top - 10)
        name = row["title"]
        if "save" in groups and task != "save":
            name = "Print · " + name
        label(pad, top + 15, name, 14 if small else 19, bold=True)
        label(
            right,
            top + 15,
            f"{row['count']} files · {row['hdus']} HDUs",
            13 if small else 16,
            "sub",
            end=True,
        )
        maximum = max(row["times"][a] for a in arms)
        for j, a in enumerate(arms):
            t = row["times"][a]
            length = span * t / maximum
            y = top + margin + j * step
            speedup = speed(row, base, a)
            label(pad, y, LABELS[a], size, a, bold=True)
            lines.append(f'<path class="track" d="M {x} {y - 11} h {span} v 12 h -{span} Z"/>')
            lines.append(
                f'<rect class="{a}" x="{x}" y="{y - 11}" height="12" width="{length:.6f}" rx="2"/>'
            )
            if length < 3:
                lines.append(f'<circle class="{a}" cx="{x + length:.6f}" cy="{y - 5}" r="2.5"/>')
            label(clock, y, show(t), size, a, end=True, bold=True)
            label(
                right,
                y,
                speedup,
                size if a == base else size + 1,
                "sub" if a == base else a,
                end=True,
                bold=a != base,
            )
        lines.append("</g>")
    bottom = head + section * len(groups)
    rule(bottom - 10)
    if small:
        label(pad, bottom + 13, "Compare bars within one task. A dash means", 12, "sub")
        label(pad, bottom + 31, "noisy repeats. Timings cover metadata only.", 12, "sub")
    else:
        label(
            pad,
            bottom + 17,
            "Compare within a task. A dash means noisy repeats. Timings cover metadata only.",
            15,
            "sub",
        )
    lines.append("</svg>")
    result = "\n".join(lines) + "\n"
    require(len(ElementTree.fromstring(result).findall("{*}g")) == len(groups), "task count")
    return result


def build(groups):
    for name, (base, tasks) in VIEW.items():
        subset = {t: groups[t] for t in tasks}
        for small in (False, True):
            yield HERE / (name + ("-mobile" if small else "") + ".svg"), svg(subset, base, small)

    html = HERE / "compare.html"
    payload = json.dumps(groups, allow_nan=False, indent=2, ensure_ascii=False).replace(
        "<", r"\u003c"
    )
    text, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: m[1] + "\n" + payload + "\n" + m[2],
        html.read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("missing chart data")
    yield html, text


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, content in build(data()):
        if args.check:
            if path.read_text() != content:
                raise ValueError(f"stale {path}")
        else:
            path.write_text(content)
