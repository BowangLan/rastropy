"""Build the FITS comparison from the frozen paired timings."""

import argparse
import json
import re

from analysis import HERE, TITLES, palomar, panels

from scripts.benchmark_charts import GUIDES, chart, figure_source


def row(name, detail, item):
    ratio, low, high = item["stock"]
    return (
        name,
        detail,
        dict(
            stock=1000 * item["times"][0],
            scoped=1000 * item["times"][-1],
            previous=1000 * item["times"][2] if len(item["times"]) == 4 else None,
            ratio=ratio if item["stable"] else None,
            low=low,
            high=high,
            note={
                "Faster": "",
                "Inconclusive": "No clear gain",
                "Unstable": "Noisy repeat",
                "Slower": "Slower",
            }[item["decision"]],
        ),
    )


def charts(data):
    for name, values in data.items():
        folder = HERE if name in ("tables", "kepler") else palomar.HERE
        yield folder, name, TITLES[name], [row(v["name"], v["detail"], v) for v in values]
    yield (
        HERE,
        "overview",
        "FITS · Call to workflow",
        [
            row("tuple(card)", "4,527 cards · Kepler", data["tables"][0]),
            row("Table.read()", "17 files · Kepler", data["tables"][3]),
            row("Header.copy()", "14 headers · Palomar", data["copy"][2]),
            row("CCDData.to_hdu()", "14 exposures · Palomar", data["hdu"][2]),
            row("Read, write and verify", "120.2 M pixels · Palomar", data["pipeline"][2]),
        ],
    )


def comparison(rows, check):
    """Refresh only the offline page's data block, preserving the hand-written markup."""
    path = HERE / "compare.html"
    page = path.read_text()
    start = '<script id="measurements" type="application/json">\n'
    if page.count(start) != 1:
        raise ValueError("Missing or ambiguous measurement block")
    left, block = page.split(start)
    _, right = block.split("</script>", 1)
    data = json.dumps(rows, indent=2, allow_nan=False)
    refreshed = left + start + data + "\n</script>" + right
    if check:
        if page != refreshed:
            raise SystemExit("Refresh the offline comparison with charts.py")
    else:
        path.write_text(refreshed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    data = {**panels(False), **panels(True)}
    comparison(data, check)
    for folder, name, title, rows in charts(data):
        for mobile in (False, True):
            path = folder / (name + ("-mobile" if mobile else "") + ".svg")
            raw = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                stock_label="Astropy",
                scoped_label="Rastropy",
                previous_label="Prior" if name in ("tables", "kepler", "pipeline") else None,
                show_saved=True,
            ).encode()
            if not check:
                path.write_bytes(raw)
            elif path.read_bytes() != raw:
                raise SystemExit(f"Regenerate {path}")
        if check:
            location = GUIDES / "fits.md" if name == "overview" else folder / "README.md"
            page, stem = figure_source(location, folder / name)
            alt = re.search(rf'src="{re.escape(stem)}\.svg" alt="([^"]+)"', page)
            labels = [f"{d['ratio']:.2f}×" for _, _, d in rows if d["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != labels:
                raise SystemExit(f"Update {name} alt text")


if __name__ == "__main__":
    main()
