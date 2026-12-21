"""Create the README figures and populate the standalone comparison from raw records."""

import argparse
import json
import re

from docs.benchmarks.development353.charts import values
from docs.benchmarks.development354.analysis import CASES, CLOCKS, HERE, description, study
from scripts.benchmark_charts import GUIDES, chart, figure_source

LABELS = {
    "wall": ("FITS to RGBA", "Read, scale and color"),
    "normalize": ("ImageNormalize", "norm(image)"),
    "color": ("Matplotlib Colormap", "cmap(intensity, bytes=True)"),
}
JOBS = {
    key: ("Photutils guide" if key == "guide" else "FITS to RGBA", description(key))
    for key in CASES
}


def panels(measured):
    yield "overview", "Image display", {key: item["wall"] for key, item in measured.items()}, JOBS
    for key, n in zip(("medium", "large", "super"), (1, 8, 24), strict=True):
        yield key, f"Palomar · {n} frame" + ("s" if n > 1 else ""), measured[key], LABELS


def details(series, labels):
    return [
        dict(
            name=labels[k][0],
            detail=labels[k][1],
            **{a: b for a, b in v.items() if a not in ("rss", "cpu")},
        )
        for k, v in series.items()
    ]


def check_alt(key, rows):
    pages = [HERE / "README.md"]
    if key in ("overview", "super"):
        pages.append(GUIDES / "images.md")
    for page in pages:
        text, stem = figure_source(page, HERE / key)
        alt = re.search(rf'src="{re.escape(stem)}\.svg" alt="([^"]+)"', text)
        ratios = [f"{v['ratio']:.2f}×" for _, _, v in rows if v["ratio"] is not None]
        if (
            not alt
            or re.findall(r"\d+\.\d+×", alt[1]) != ratios
            or f'srcset="{stem}-mobile.svg"' not in text
        ):
            raise ValueError("Missing alternative or wrong ratios for " + stem)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    def write(file, payload):
        if args.check:
            if (HERE / file).read_bytes() != payload.encode():
                raise ValueError("Stale " + file)
        else:
            (HERE / file).write_text(payload)

    data = {}
    measured = study()
    for key, title, series, labels in panels(measured):
        if key != "overview" and list(series) != list(CLOCKS):
            raise ValueError("Missing clock")
        data[key] = details(series, labels)
        rows = list(values(series, labels))
        for mobile in (False, True):
            payload = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                stock_label="Stock",
                previous_label="Prior",
                show_saved=True,
            )
            write(key + ("-mobile" if mobile else "") + ".svg", payload)
        if args.check:
            check_alt(key, rows)
    payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    html, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: f"{m[1]}\n{payload}\n{m[2]}",
        (HERE / "compare.html").read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("Missing data block")
    write("compare.html", html)


if __name__ == "__main__":
    main()
