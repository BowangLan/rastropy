"""Create desktop, mobile and standalone comparisons from the same records."""

import argparse
import json
import re

from docs.benchmarks.development352.analysis import TIERS
from docs.benchmarks.development353.charts import values
from docs.benchmarks.development356 import breakdown, method
from docs.benchmarks.development356.analysis import records, results
from docs.benchmarks.development356.run import HERE
from scripts.benchmark_charts import GUIDES, chart, figure_source

TITLES = {"guide": "M17 · Eight-tile mosaic", "color": "M17 · Colorizer.to_rgba"}


def record(name, detail, value):
    def status(s):
        return "Unstable" if s == "Unstable repeat" else s

    return dict(
        name=name,
        detail=detail,
        times=value["seconds"],
        stock=value["ratios"][1],
        extra=value["ratios"][2],
        decision=status(value["decisions"][0]),
        incremental=status(value["decisions"][1]),
    )


def comparisons():
    data = results()["super"]
    calls = method.results()
    guide = [
        record(name, detail, data[k])
        for k, name, detail in [
            ("wall", "Whole guide", "Files, mosaics and plots"),
            ("first", "First coadd", "New coordinates"),
            ("final", "Final coadd", "Reused coordinates"),
            ("exports", "Save three plots", "PNG, SVG and PDF"),
        ]
    ]
    sizes = ("1,025,430", "2,075,543", "3,961,800")
    color = [
        record(f"{n} tiles", f"{p} pixels", calls[t])
        for n, p, t in zip((2, 4, 8), sizes, TIERS, strict=True)
    ]
    return dict(guide=guide, color=color)


def figures(data):
    for task, group in data.items():
        rows = list(enumerate(group))
        labels = {i: (row["name"], row["detail"]) for i, row in rows}
        yield task, TITLES[task], list(values(dict(rows), labels))


def alt(task, rows):
    base = "Matplotlib" if task == "color" else "Astropy and Reproject"
    label = base + ", prior Rastropy and current Rastropy for " + TITLES[task] + "."
    for name, _, result in rows:
        gain = result["ratio"]
        label += f" {name} " + (f"{gain:.2f}×." if gain is not None else "noisy repeat.")
    return label


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    def write(path, content):
        if args.check:
            if path.read_bytes() != content.encode():
                raise ValueError("Stale " + path.name)
        else:
            path.write_text(content)

    totals = list(breakdown.elapsed(records()["super"]))
    for mobile in (False, True):
        filename = "breakdown-mobile.svg" if mobile else "breakdown.svg"
        write(HERE / filename, breakdown.chart(totals, mobile))
    if args.check:
        for page in (HERE / "README.md", GUIDES / "images.md"):
            doc, stem = figure_source(page, HERE / "breakdown")
            if (
                f'src="{stem}.svg" alt="{breakdown.alt(totals)}"' not in doc
                or f'srcset="{stem}-mobile.svg"' not in doc
            ):
                raise ValueError("Missing time breakdown")
    data = comparisons()
    for task, title, rows in figures(data):
        for mobile in [False, True]:
            fig = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                previous_label="Prior",
                stock_label="Stock" if task == "color" else "Astropy",
                show_saved=True,
            )
            write(HERE / (task + ("-mobile" if mobile else "") + ".svg"), fig)
        if args.check:
            pages = [HERE / "README.md"]
            if task == "guide":
                pages.append(GUIDES / "images.md")
            for page in pages:
                doc, stem = figure_source(page, HERE / task)
                if (
                    f'src="{stem}.svg" alt="{alt(task, rows)}"' not in doc
                    or f'srcset="{stem}-mobile.svg"' not in doc
                ):
                    raise ValueError("Stale or absent description " + str(stem))

    file = HERE / "compare.html"
    payload = json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False)
    page, hit = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: f"{m[1]}\n{payload}\n{m[2]}",
        file.read_text(),
        flags=re.S,
    )
    if hit != 1:
        raise ValueError("Expected exactly one data block")
    write(file, page)


if __name__ == "__main__":
    main()
