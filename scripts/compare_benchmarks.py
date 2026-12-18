"""Generate a portable interactive version of the three README comparisons."""

import argparse
from html import escape
from pathlib import Path

from scripts.benchmark_charts import (
    FILE_SCOPES,
    FILES,
    METHOD_SCOPES,
    METHODS,
    ROOT,
    measurements,
)
from scripts.workflow_charts import elapsed, projects

TEMPLATE = Path(__file__).with_name("benchmarks_template.html")
OUTPUT = ROOT / "docs/compare.html"
REPORTS = "https://github.com/BowangLan/rastropy/blob/main/docs/benchmarks"

# Explanations attach to input cases. The charts supply the order, timings and scopes.
METHOD_NOTES = {
    "tess": "Rust prepares the FITS cards and SIP coefficients. Astropy builds the projection.",
    "large": "Rust finds times in a prepared index. Astropy selects and returns the rows.",
    "full": "Rust parses decimal MJD text and formats Julian dates in memory.",
    "mean": "Rust computes leave-one-out means without constructing each omitted sample.",
    "million": "Rust checks that the times are ordered so Astropy can skip sorting.",
    "shuffled": "The same dates are shuffled. Astropy sorts them and the interval includes 1×.",
}
FILE_NOTES = {
    "export": "Read ten FITS headers and write 80 sky positions. Pixel data stays on disk.",
    "large": "Read 17 FITS files, construct the series, look up event times and write ECSV.",
    "file": "Read and convert decimal timestamps from the NANOGrav sample and write ASCII.",
    "survey": "Read the SDSS catalog, estimate three statistics per redshift bin and write ECSV.",
}
DETAILS = {
    "Gammapy": "The three scopes accelerate sensitivity, covariance and WStat evaluations.",
    "Astroplan": "This schedule needed a correction before it could run.",
    "spectral-cube": "This run stops at the H I velocity plot.",
}
NOTES = {"Astroplan": "Corrected", "spectral-cube": "Partial"}


def item(name, detail, m, extra, study, *, method=False):
    """One independent linear scale per pair. Keep both numbers readable without color."""
    if not m["stable"]:
        raise ValueError(f"Review unstable stock timings for {name}")
    a, b = m["stock"], m["scoped"]
    scope = ""
    if "scope" in m:
        scope = f'<small class="scope">{escape(m["scope"])}()</small>'
        unit, divisor = ("s", 1000) if max(a, b) >= 10000 else ("ms", 1)
        first, second = (f"{value / divisor:,.3f} {unit}" for value in (a, b))
        if method:
            call = {
                "Time(…).to_value(…)": (
                    'Time(dates, format="mjd", scale="utc").to_value("jd", subfmt="bytes")'
                ),
                "jackknife_stats(x, np.mean)": "stats.jackknife_stats(x, np.mean)",
            }.get(name, name)
            code = f"original = {call}\nwith rastropy.{m['scope']}():\n    accelerated = {call}"
            extra += f"<pre><code>{escape(code)}</code></pre>"
    else:
        first, second = (elapsed(m, arm) for arm in ("stock", "scoped"))
    low, high = m["low"], m["high"]
    remark = m.get("note") or NOTES.get(name) or f"{low:.2f}–{high:.2f}×"
    return f"""<details>
<summary>
<span class="label"><b>{escape(name)}</b>{scope}<small>{escape(detail)}</small></span>
<span class="plot" aria-hidden="true">
<span class="line stock"><span style="width:{100 * a / max(a, b):.5f}%"></span></span>
<span class="line fast"><span style="width:{100 * b / max(a, b):.5f}%"></span></span>
</span>
<span class="times">
<span class="stock"><span class="sr">Original </span>{first}</span>
<span class="fast"><span class="sr">Rastropy </span>{second}</span>
</span>
<span class="gain"><strong>{m["ratio"]:.2f}×</strong><small>{remark}</small></span>
<span class="expand" aria-hidden="true"></span>
</summary>
<section>{extra}
<small>Paired speedup {m["ratio"]:.3f}× · 95% interval [{low:.3f}, {high:.3f}] ·
<a href="{REPORTS}/development{study}/REPORT.md" target="_blank" rel="noopener">Report</a></small>
</section>
</details>"""


def astropy_rows(method):
    cases, scopes = (METHODS, METHOD_SCOPES) if method else (FILES, FILE_SCOPES)
    for name, detail, study, case in cases:
        m = measurements(study, case, scopes=scopes)
        notes = METHOD_NOTES if method else FILE_NOTES
        yield item(name, detail, m, f"<p>{notes[case]}</p>", study, method=method)


def project_rows():
    for m in projects():
        name = m["name"]
        description = DETAILS.get(name, "")
        extra = (
            f"<p>{description} {m['rounds']} paired rounds. "
            f"Original / repeat {m['control']:.3f}× [{m['left']:.3f}, {m['right']:.3f}].</p>"
        )
        yield item(name, m["detail"], m, extra, m["study"])


def panel(key, heading, hint, rows):
    footer = "Shorter is faster. Compare bars within a row. Ranges are 95% bootstrap intervals."
    if key == "projects":
        footer += " One of ten selected projects cleared 100×. Usage frequencies are unknown."
    items = "\n".join(rows)
    return f"""<div id="{key}">
<p class="hint">{hint}</p>
<div class="cols"><span>{heading}</span><span>Median elapsed time</span><span>Speedup</span></div>
{items}
<footer>{footer}</footer>
</div>"""


def render():
    panels = [
        panel(
            "methods",
            "Astropy call",
            "The lower bar uses the scope shown under each call. Open a row for Python code.",
            astropy_rows(True),
        ),
        panel(
            "files",
            "File-based job",
            "These jobs include local file input and output. Open a row for the measured steps.",
            astropy_rows(False),
        ),
        panel(
            "projects",
            "Astronomy project",
            "Original uses the unmodified packages. Rastropy can accelerate Astropy or its caller.",
            project_rows(),
        ),
    ]
    return TEMPLATE.read_text().replace("<!-- comparisons -->", "\n".join(panels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    data = render().encode()
    if parser.parse_args().check:
        if OUTPUT.read_bytes() != data:
            raise SystemExit("Run uv run --locked python -m scripts.compare_benchmarks")
    else:
        OUTPUT.write_bytes(data)


if __name__ == "__main__":
    main()
