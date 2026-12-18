"""Render the SDSS name lookup and file job on the same four hosts."""

import argparse
import re

from docs.benchmarks.development335 import report as study
from scripts.benchmark_charts import chart


def panels(jobs):
    labels = ("table.loc_indices[names]", "Select matching rows", "FITS to FITS")
    captions = (
        "Rust searches the index for all names.",
        "Astropy gathers the rows and their index.",
        "Also read FITS, build the index and write FITS.",
    )
    for size, n in study.SIZES.items():
        targets = jobs[0][size]["info"]["requests"]
        bands = "Five bands" if size == "super" else "One band"
        details = (f"{targets:,} names", f"{n:,} rows", f"{bands} per quasar")
        rows = [
            (label, detail, dict(m, work=caption))
            for label, detail, caption, m in zip(
                labels, details, captions, study.rows(jobs, size), strict=True
            )
        ]
        yield size, f"SDSS · {n:,} rows", rows


def main(check):
    jobs = study.load()
    for size, title, rows in panels(jobs):
        for mobile in (False, True):
            data = chart(title, rows, mobile, seconds_at_ms=1000, show_saved=True).encode()
            path = study.HERE / (size + ("-mobile" if mobile else "") + ".svg")
            if check:
                if path.read_bytes() != data:
                    raise SystemExit(f"Regenerate {path}")
            else:
                path.write_bytes(data)
        if check:
            page = (study.HERE / "README.md").read_text()
            alt = re.search(rf'src="{size}\.svg" alt="([^"]+)"', page)
            expected = [f"{m['ratio']:.2f}×" for _, _, m in rows if m["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                raise SystemExit(f"Refresh {size} alt text")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
