"""Regenerate readable timings, plots and the standalone comparison."""

import argparse
import json
import re

from docs.benchmarks.development353.charts import values
from docs.benchmarks.development357.analysis import NAMES, results
from docs.benchmarks.development357.run import HERE, INPUTS
from scripts.benchmark_charts import chart


def comparisons():
    data = {}
    for key, series in results().items():
        _, _, _, n, fields, cards, left = INPUTS[key]
        rows = [
            ("strip", "Header.strip()", f"{cards} cards → {left}"),
            ("primary", "fits.PrimaryHDU(…)", f"Header from {fields} columns"),
            ("maps", "Catalog → 20 FITS maps", f"{n:,} catalog rows"),
        ]
        data[key] = [
            dict(
                name=name,
                detail=detail,
                **{k: v for k, v in series[clock].items() if k not in ("control", "cpu")},
            )
            for clock, name, detail in rows
        ]
    return data


def figures(data):
    for tier, group in data.items():
        labels = {i: (r["name"], r["detail"]) for i, r in enumerate(group)}
        yield tier, "SDSS · " + NAMES[tier], list(values(dict(enumerate(group)), labels))


def alt(tier, rows, *, intro=False):
    text = f"{NAMES[tier]} with Astropy, Rastropy header copies alone and both optimizations."
    if intro:
        text = f"{NAMES[tier]} median times for Astropy and Rastropy."
    for name, _, r in rows:
        gain = r["ratio"]
        text += f" {name} {r['stock']:.3f} ms vs {r['scoped']:.3f} ms, "
        text += f"{gain:.2f}×." if gain is not None else "speedup withheld."
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    def write(path, text):
        if args.check:
            if path.read_bytes() != text.encode():
                raise ValueError("Stale " + path.name)
        else:
            path.write_text(text)

    data = comparisons()
    for tier, title, rows in figures(data):
        for intro in [True, False] if tier == "large" else [False]:
            basename = "intro" if intro else tier
            for mobile in [False, True]:
                fig = chart(
                    title,
                    rows,
                    mobile,
                    seconds_at_ms=1000,
                    previous_label=None if intro else "Copy",
                    stock_label="Astropy",
                    show_saved=True,
                )
                write(HERE / (basename + ("-mobile" if mobile else "") + ".svg"), fig)
            if args.check:
                folder = HERE.parents[2] if intro else HERE
                doc = (folder / "README.md").read_text()
                stem = (HERE / basename).relative_to(folder)
                if (
                    f'src="{stem}.svg" alt="{alt(tier, rows, intro=intro)}"' not in doc
                    or f'srcset="{stem}-mobile.svg"' not in doc
                ):
                    raise ValueError("Stale description " + str(stem))
    path = HERE / "compare.html"
    payload = json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False)
    page, hits = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: f"{m[1]}\n{payload}\n{m[2]}",
        path.read_text(),
        flags=re.S,
    )
    if hits != 1:
        raise ValueError("Expected exactly one data block")
    write(path, page)


if __name__ == "__main__":
    main()
