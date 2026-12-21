"""Rebuild the static and interactive comparisons from the same paired visits."""

import argparse
import json
import re

from docs.benchmarks.development352.analysis import TIERS, results
from docs.benchmarks.development352.run import ARMS, HERE
from scripts.benchmark_charts import GUIDES, chart, figure_source

CLOCKS = {"wall": "Full jobs", "first": "First pass", "final": "Final pass"}


def rows(data, clock):
    for t, n in zip(TIERS, (2, 4, 8), strict=True):
        row = data[t][clock]
        title, detail = {
            "wall": ("Full guide", "3 passes and plots") if n == 8 else ("Reduction", "2 passes"),
            "first": ("First coadd", "new coordinates"),
            "final": ("Final coadd", "background matching"),
        }[clock]
        yield f"{n} tiles · {title}", detail, row


def series(entries):
    for name, detail, row in entries:
        times = row["seconds"]
        speed, lo, hi = row["ratios"][1]
        verdict = row["decisions"][0]
        note = {
            "Unstable repeat": "Unstable",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
        }.get(verdict, "")
        yield (
            name,
            detail,
            dict(
                stock=times["stock"] * 1000,
                previous=times["previous"] * 1000,
                scoped=times["current"] * 1000,
                ratio=None if verdict == "Unstable repeat" else speed,
                low=lo,
                high=hi,
                note=note,
            ),
        )


def interactive(groups):
    for entries in groups.values():
        for name, detail, row in entries:
            yield dict(
                title=name,
                subtitle=detail,
                times=[row["seconds"][arm] for arm in ARMS],
                stock=row["ratios"][1],
                extra=row["ratios"][2],
                stable=row["decisions"][0] != "Unstable repeat",
                decision=row["decisions"][0],
                incremental=row["decisions"][1],
            )


def check_alt(field, entries):
    page = GUIDES / "images.md" if field == "guide" else HERE / "README.md"
    readme, stem = figure_source(page, HERE / field)
    match = re.search(rf'src="{re.escape(stem)}\.svg" alt="([^"]+)"', readme)
    expected = [f"{m['ratio']:.2f}×" for _, _, m in entries if m["ratio"] is not None]
    if (
        not match
        or re.findall(r"[\d.]+×", match[1]) != expected
        or f'srcset="{stem}-mobile.svg"' not in readme
    ):
        raise SystemExit(f"Stale figure or alt text for {field}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    def save(name, text):
        if args.check:
            if (HERE / name).read_bytes() != text.encode():
                raise SystemExit(f"Stale chart {name}")
        else:
            (HERE / name).write_text(text)

    data = results()
    groups = {clock: list(rows(data, clock)) for clock in CLOCKS}
    content = json.dumps(list(interactive(groups)), indent=2, ensure_ascii=False, allow_nan=False)
    page = (HERE / "compare.html").read_text()
    page, count = re.subn(
        r'(<script id="measurements" type="application/json">).*?(</script>)',
        lambda match: f"{match[1]}\n{content}\n{match[2]}",
        page,
        flags=re.S,
    )
    if count != 1:
        raise SystemExit("Missing or repeated chart data")
    save("compare.html", page)

    groups["guide"] = [entries[-1] for entries in groups.values()]
    for field, records in groups.items():
        entries = list(series(records))
        for mobile, name in [(False, field + ".svg"), (True, field + "-mobile.svg")]:
            svg = chart(
                "M17 · " + CLOCKS.get(field, "Eight tiles"),
                entries,
                mobile,
                seconds_at_ms=1000,
                stock_label="Astropy",
                previous_label="Prior",
                scoped_label="Rastropy",
                show_saved=True,
            )
            save(name, svg)
        if args.check:
            check_alt(field, entries)


if __name__ == "__main__":
    main()
