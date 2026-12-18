"""Render the SDSS constructor and file job on the same four hosts."""

import argparse
import re

from docs.benchmarks.development334 import confirmation as study
from scripts.benchmark_charts import chart


def panels(jobs):
    details = (
        "Rebuild from a sorted Row list",
        "Read, sort, rebuild and write",
        "Table from seven-field tuples",
        "Table from keyed records",
    )
    for size, n in study.SIZES.items():
        rows = []
        for m, detail in zip(study.rows(jobs, size), details, strict=True):
            metrics = {k: m[k] for k in ("stock", "scoped", "low", "high", "ratio", "note")}
            rows.append((m["label"], detail, metrics))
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
