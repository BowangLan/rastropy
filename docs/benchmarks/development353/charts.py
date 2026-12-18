"""Regenerate README charts and the interactive comparisons from the paired reports."""

import argparse
import json
import re

from docs.benchmarks.development353.analysis import HERE, MAP, NOTEBOOK, SIZES, results
from scripts.benchmark_charts import chart


def values(series, labels):
    for key, row in series.items():
        speed, lo, hi = row["stock"]
        times = row["times"]
        note = {
            "Unstable": "Noisy repeat",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
        }.get(row["decision"], "")
        v = dict(
            stock=1000 * times["stock"],
            scoped=1000 * times["current"],
            ratio=None if row["decision"] == "Unstable" else speed,
            low=lo,
            high=hi,
            note=note,
        )
        if "previous" in times:
            v["previous"] = 1000 * times["previous"]
        yield *labels[key], v


def figures(book, sky):
    yield "kepler", "Kepler-69 · 17 cells", list(values(book, NOTEBOOK)), True
    groups = {t: list(values(s, MAP)) for t, s in sky.items()}
    yield "field", "ZTF · 899,259 sources", groups["super"], False
    for i, (task, (title, _)) in enumerate(MAP.items()):
        rows = [(f"{n:,} sources", MAP[task][1], groups[t][i][2]) for t, n in SIZES.items()]
        yield task, "ZTF · " + title, rows, False


def data(book, sky):
    def group(rows, labels):
        return [
            dict(
                name=labels[k][0],
                detail=labels[k][1],
                **{name: v for name, v in row.items() if name not in ("rss", "cpu")},
            )
            for k, row in rows.items()
        ]

    return dict(kepler=group(book, NOTEBOOK), **{t: group(s, MAP) for t, s in sky.items()})


def verify_text(key, rows):
    folder = HERE.parents[2] if key in ("kepler", "field") else HERE
    stem = (HERE / key).relative_to(folder).as_posix()
    content = (folder / "README.md").read_text()
    ratios = [f"{v['ratio']:.2f}×" for _, _, v in rows if v["ratio"] is not None]
    alt = re.search(rf'src="{stem}\.svg" alt="([^"]+)"', content)
    if (
        not alt
        or re.findall(r"\d+\.\d+×", alt[1]) != ratios
        or f'srcset="{stem}-mobile.svg"' not in content
    ):
        raise ValueError("Stale alt text " + key)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    def write(name, payload):
        path = HERE / name
        if args.check:
            if path.read_bytes() != payload.encode():
                raise ValueError("Stale " + name)
        else:
            path.write_text(payload)

    book, sky = results()
    for key, title, rows, previous in figures(book, sky):
        for mobile in (False, True):
            svg = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                stock_label="Stock",
                previous_label="Prior" if previous else None,
                show_saved=True,
            )
            write(key + ("-mobile" if mobile else "") + ".svg", svg)
        if args.check:
            verify_text(key, rows)
    payload = json.dumps(data(book, sky), indent=2, ensure_ascii=False, allow_nan=False)
    tmpl = (HERE / "compare.html").read_text()
    page, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: f"{m[1]}\n{payload}\n{m[2]}",
        tmpl,
        flags=re.S,
    )
    if n != 1:
        raise ValueError("Expected one set of timings")
    write("compare.html", page)


if __name__ == "__main__":
    main()
