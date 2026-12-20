"""Generate portable interactive versions of the README comparisons."""

import argparse
import json
from html import escape
from pathlib import Path

from docs.benchmarks.development334 import confirmation as catalogs
from docs.benchmarks.development335 import report as names
from docs.benchmarks.development336 import report as gathers
from docs.benchmarks.development339 import analysis as fits
from docs.benchmarks.development341 import analysis as wcs
from docs.benchmarks.development342 import analysis as quantities
from docs.benchmarks.development343 import analysis as iteration
from docs.benchmarks.development344 import analysis as maps
from docs.benchmarks.development345 import report as dense
from docs.benchmarks.development346 import charts as writer
from docs.benchmarks.development347 import report as packed
from docs.benchmarks.development348 import charts as direct
from docs.benchmarks.development349 import charts as table_io
from docs.benchmarks.development350 import charts as indexing
from docs.benchmarks.development351 import analysis as minuit
from docs.benchmarks.development353 import analysis as legends
from docs.benchmarks.development354 import analysis as rendering
from docs.benchmarks.development355 import analysis as transits
from docs.benchmarks.development356 import method as mosaic_colors
from docs.benchmarks.development357 import analysis as sdss_maps
from docs.benchmarks.development358 import analysis as sdss_scripts
from docs.benchmarks.development359 import analysis as jackknife
from docs.benchmarks.development360 import charts as pixel_charts
from docs.benchmarks.development360.analysis import for_chart as pixel_pair
from docs.benchmarks.development361 import charts as angle_charts
from docs.benchmarks.development361.analysis import for_chart as angle_pair
from docs.benchmarks.development362 import charts as stack_charts
from docs.benchmarks.development362.analysis import for_chart as stack_pair
from docs.benchmarks.development363 import charts as earth_charts
from docs.benchmarks.development363.analysis import for_chart as earth_pair
from docs.benchmarks.development364 import charts as ft2_charts
from docs.benchmarks.development364.analysis import for_chart as ft2_pair
from docs.benchmarks.development365 import charts as motion_charts
from docs.benchmarks.development366 import charts as cosmology_charts
from docs.benchmarks.development367 import charts as record_charts
from docs.benchmarks.development369 import analysis as keyword_stats
from docs.benchmarks.development370 import analysis as metadata_stats
from docs.benchmarks.development372 import analysis as summary_stats
from docs.benchmarks.development373 import analysis as image_stats
from docs.benchmarks.development373 import snippets as image_code
from docs.benchmarks.development374 import analysis as open_stats
from docs.benchmarks.development374 import snippets as open_code
from docs.benchmarks.development375 import analysis as zscale_stats
from docs.benchmarks.development375 import snippets as zscale_code
from docs.benchmarks.development376 import analysis as unsigned_stats
from docs.benchmarks.development376 import snippets as unsigned_code
from docs.benchmarks.development377 import analysis as mask_stats
from docs.benchmarks.development377 import snippets as mask_code
from docs.benchmarks.development377.charts import ORDER as MASK_ORDER
from docs.benchmarks.development378 import analysis as common_stats
from docs.benchmarks.development378.charts import INFO as COMMON_INFO
from docs.benchmarks.development378.snippets import scopes as common_scopes
from scripts import solar_charts as solar
from scripts.benchmark_charts import (
    FILE_SCOPES,
    FILES,
    METHOD_SCOPES,
    METHODS,
    ROOT,
    measurements,
    surveys,
)
from scripts.bootstrap_charts import SIZES, STATS, interval
from scripts.bootstrap_charts import measurements as bootstrap_measurements
from scripts.ccd_charts import OPERATIONS, arithmetic_rows
from scripts.ccd_charts import rows as ccd_measurements
from scripts.position_charts import CALL, STAGES, sdss_row
from scripts.position_charts import rows as position_measurements
from scripts.range_charts import CALLS as RANGE_CALLS
from scripts.range_charts import rows as range_rows
from scripts.scatter_charts import rows as scatter_measurements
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
    "reproject": (
        "The eight M17 tiles go through three coadds. Astropy supplies the forward projection. "
        "Rust checks the return on the first pass and reuses the coordinates on later passes. "
        "The full time includes local reads, background matching and three plot exports. "
        "Rust also combines linear scaling and palette lookup for eligible images."
    ),
    "photutils": (
        "The aperture guide runs all 35 blocks and writes four images in memory. "
        "Gaussian rendering and image limits took 392.00 ms. Adding image rendering "
        "took 390.18 ms. The additional gain was below the 5% threshold."
    ),
    "Lightkurve": (
        "The 17 cells include all nine plots. Transit search, clipping, binning, units "
        "and FITS acceleration took 17.42 s. Adding accelerate_plot_legends() "
        "brought this to 14.16 s on the same runner, a further 1.23×."
    ),
    "ccdproc": (
        "All 31 guide statements with accelerate_ccdproc() and "
        "accelerate_uncertainties(ccd_arithmetic=True). Rust handled 14 CCDData operations. "
        "With the option off it took 13.61 ms. Prior CCD mode took 13.11 ms."
    ),
    "Gammapy": (
        "The full tutorial includes sensitivity, covariance, WStat, spectrum fits and copies "
        "of sky regions, WCS and maps. For 132 normalization fits, Minuit chooses trial "
        "values. Rastropy evaluates eligible observations together at the same value."
    ),
    "Astroplan": "This schedule needed a correction before it could run.",
    "spectral-cube": "This run stops at the H I velocity plot.",
}
NOTES = {"Astroplan": "Corrected", "spectral-cube": "Partial"}


def saved(ratio):
    """Convert the paired ratio to the fraction of original time avoided."""
    value = 100 * (1 - 1 / ratio)
    if value >= 99.95:
        return ">99.9%"
    return f"{value:z.1f}%"


def example(name, m, context):
    call = {
        "Time(…).to_value(…)": (
            'Time(dates, format="mjd", scale="utc").to_value("jd", subfmt="bytes")'
        ),
        "jackknife_stats(x, np.mean)": "stats.jackknife_stats(x, np.mean)",
    }.get(name, m.get("call", name))
    return f"original = {call}\nwith rastropy.{context}:\n    accelerated = {call}"


def quick_compare():
    """Show paired clocks for a method and a related job on separate scales."""
    groups = []
    for program, case, key, m, full in surveys():
        full["label"] = "File to file · " + full["label"]
        groups.append(
            dict(
                name=program,
                code=example(m["label"], m, m["scope"] + "()"),
                note=METHOD_NOTES[case] + " " + FILE_NOTES[key],
                rows=[m, full],
            )
        )
    return comparison_page(groups, "The two tasks were timed separately.")


def comparison_page(groups, footnote):
    payload = json.dumps(groups, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    template = TEMPLATE.with_name("quick_compare.html").read_text()
    return template.replace("FOOTNOTE", escape(footnote)).replace("RECORDS", payload)


def range_compare():
    groups = []
    tasks = {
        "minimum": "Brightest visit · np.nanmin",
        "maximum": "Faintest visit · np.nanmax",
        "total": "Parquet to ECSV",
    }
    for size in zip(*(range_rows(task) for task in tasks), strict=True):
        sources, visits, _ = size[0]
        rows = []
        for label, (n, count, m) in zip(tasks.values(), size, strict=True):
            if (n, count) != (sources, visits):
                raise ValueError("Inconsistent ZTF sizes")
            rows.append(dict(label=label, input=f"ZTF DR24 · {sources}", **m))
        groups.append(
            dict(
                name=visits,
                rows=rows,
                code=(
                    "with rastropy.accelerate_tables(aggregate=True):\n"
                    "    bright = grouped.groups.aggregate(np.nanmin)\n"
                    "    faint = grouped.groups.aggregate(np.nanmax)"
                ),
                note="Astropy uses the same two calls without the scope. The full job also reads, "
                "filters and groups the visits and writes sources spanning at least 0.5 mag.",
            )
        )
    return comparison_page(groups, "Both calls are included in the file job.")


def solar_compare():
    records = solar.measure()
    groups = [
        dict(
            name="SunPy",
            rows=[
                dict(label=label, input=detail, **m)
                for label, detail, m in solar.rows(records, "gallery")
            ],
            code=(
                "from runpy import run_path\n"
                "with rastropy.accelerate_geometry(workers=1):\n"
                '    run_path("reprojected_map.py", run_name="__main__")'
            ),
            note="The full example opens the AIA image, reprojects it twice and draws "
            "both figures. The other tabs measure calculations on prepared grids.",
        )
    ]
    for tier, n in zip(solar.TIERS, (1024, 2048, 4096), strict=True):
        entries = list(solar.rows(records, tier))
        groups.append(
            dict(
                name=f"{n:,}²",
                rows=[dict(label=label, input=detail, **m) for label, detail, m in entries],
                code=(
                    "from astropy.coordinates import SphericalRepresentation as S\n"
                    "with rastropy.accelerate_geometry(workers=1):\n"
                    "    rotated = points.transform(matrix)\n"
                    "    distance = rotated.norm()\n"
                    "    sky = S.from_cartesian(rotated)\n"
                    "    result = sky.to_cartesian()"
                ),
                note="Each grid samples the same SDO/AIA image. The method labels show the backend "
                "inside the scope. The combined time includes entering and leaving it.",
            )
        )
    return comparison_page(groups, "The SunPy tab shows the complete job.")


def solar_rows():
    records = solar.measure()
    for tier in solar.TIERS:
        for label, detail, m in solar.rows(records, tier):
            method = label != solar.SEQUENCE
            if method:
                note = next(desc for call, desc in solar.CALLS.values() if call == label)
                if label.startswith("S."):
                    note += " S is astropy.coordinates.SphericalRepresentation."
            else:
                note = (
                    "Rotate, measure distance and convert to spherical coordinates and back. "
                    "This time includes entering and leaving the scope."
                )
            _, low, high = m["repeat"]
            extra = (
                f"<p>{note} Previous Rastropy {m['previous']:,.3f} ms. "
                f"Stock repeat interval [{low:.3f}, {high:.3f}].</p>"
            )
            yield item(label, detail, m, extra, 330, method=method)


def item(name, detail, m, extra, study, *, method=False):
    """One independent linear scale per pair. Keep both numbers readable without color."""
    if not m["stable"] and ("ratio" not in m or m["ratio"] is not None):
        raise ValueError(f"Review unstable stock timings for {name}")
    a, b = m["stock"], m["scoped"]
    scope = ""
    if "scope" in m:
        context = f"{m['scope']}({m.get('arguments', '')})"
        scope = f'<small class="scope">{escape(context)}</small>'
        if second_scope := m.get("second_scope"):
            arg = m.get("second_arguments", "")
            scope += f'<small class="scope">{escape(second_scope)}({escape(arg)})</small>'
        for key in ("third_scope", "fourth_scope"):
            if more := m.get(key):
                scope += f'<small class="scope">{escape(more)}()</small>'
        if m.get("microseconds") and max(a, b) < 1:
            first, second = (f"{value * 1000:.2f} µs" for value in (a, b))
        else:
            unit, divisor = ("s", 1000) if max(a, b) >= 10000 else ("ms", 1)
            first, second = (f"{value / divisor:,.3f} {unit}" for value in (a, b))
        if method:
            if second_scope:
                context += f", rastropy.{second_scope}({arg})"
            code = example(name, m, context)
            extra += f"<pre><code>{escape(code)}</code></pre>"
    else:
        first, second = (elapsed(m, arm) for arm in ("stock", "scoped"))
    low, high = m["low"], m["high"]
    remark = m.get("note") or NOTES.get(name)
    if m["stable"]:
        gain = f'<strong data-saved="{escape(saved(m["ratio"]))}">{m["ratio"]:.2f}×</strong>'
        if not remark:
            limits = escape(f"{saved(low)} to {saved(high)}")
            remark = f'<span data-saved="{limits}">{low:.2f}–{high:.2f}×</span>'
        estimate = f"Paired speedup {m['ratio']:.3f}× · 95% interval [{low:.3f}, {high:.3f}]"
    else:
        gain = "<strong>—</strong>"
        remark = remark or "Noisy repeat"
        estimate = m.get(
            "unstable_reason", "Speedup withheld because the two original runs disagreed"
        )
    report_path = m.get("report_file", "RESULTS.md" if study == 334 else "REPORT.md")
    report_url = f"{REPORTS}/development{study}/{report_path}"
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
<span class="gain">{gain}<small>{remark}</small></span>
<span class="expand" aria-hidden="true"></span>
</summary>
<section>{extra}
<small>{estimate} ·
<a href="{report_url}" target="_blank" rel="noopener">Report</a></small>
</section>
</details>"""


def common_rows():
    """Show the 11 prespecified tasks together, with the list example separated by its label."""
    for key, row in common_stats.data().items():
        score = row["score"]
        names = common_scopes(key)
        first = names[0].partition("(")[0]
        ratio, lo, hi = score["paired"]
        unit, explanation = COMMON_INFO[key]
        fn = row["case"]["function"]
        m = dict(
            stock=row["times"]["stock"],
            scoped=row["times"]["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope=first,
            arguments=names[0][len(first) + 1 : -1],
            call=fn + "(*next(inputs))",
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        if len(names) == 2:
            m["second_scope"] = names[1].removesuffix("()")
        setup = (
            "import os\nfrom pathlib import Path\nimport rastropy\n"
            f"from examples.common_calls import {fn}\n"
            "from docs.benchmarks.development378.inputs import prepare\n\n"
            "folder = Path(os.environ['COMMON_INPUTS'])\n"
            f"inputs = iter([prepare(folder, {key!r}) for _ in range(2)])"
        )
        extra = (
            f"<p>{escape(explanation)} Run from the repository root. "
            "Set COMMON_INPUTS to the directory of downloaded files. "
            "Prepare both sets of arguments before the calls. The timer excludes this step.</p>"
            f"<pre>{escape(setup)}</pre>"
        )
        if key == "collect":
            unit = "Additional case · " + unit
        yield item(row["usage"]["expr"], unit, m, extra, 378, method=True)


def mask_rows(groups, clock):
    """Keep the map write outside the read scope and release the first large table."""
    for key in MASK_ORDER:
        row = groups[key]
        q = row["clocks"][clock]
        score = q["scores"]["stock-current"]
        ratio, lo, hi = score["paired"]
        read = clock == "read"
        title = "Table.read · FITS masks" if read else "FITS table → sky map"
        detail = f"{row['title']} · {row['rows']:,} rows"
        m = dict(
            stock=q["times"]["stock"],
            scoped=q["times"]["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits_tables",
            arguments="masks=True",
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        instruction = "Use fresh output paths. " if not read else ""
        setup = mask_code.setup(clock)
        setup += "\nfrom pathlib import Path\nimport os\n\n"
        filename = mask_stats.CATALOGS[key].filename
        setup += f"path = Path(os.environ['CATALOG_INPUTS']) / {filename!r}"
        code = mask_code.example(key, clock).removeprefix(mask_code.setup(clock) + "\n\n")
        extra = (
            f"<p>{escape(mask_code.detail(key))} {instruction}"
            "Set CATALOG_INPUTS to the directory of FITS files. "
            "Free the first table before the second read.</p>"
            f"<pre>{escape(setup)}</pre><pre><code>{escape(code)}</code></pre>"
        )
        yield item(title, detail, m, extra, 377)


def unsigned_rows(groups, method):
    """Separate pixel decoding from the complete tasks that use those pixels."""
    for task, row in groups.items():
        if method == row["job"]:
            continue
        title = "fits.getdata · unsigned"
        detail = f"{row['title']} · {row['pixels']:,} pixels"
        score = row["scores"]["stock-current"]
        ratio, lo, hi = score["paired"]
        times = row["times"]
        m = dict(
            stock=times["stock"],
            scoped=times["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits_getdata",
            arguments="unsigned=True",
            call=unsigned_code.operation(task),
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        note = unsigned_code.description(task)
        if task in ("mean6", "stack"):
            note += " Choose two new output paths."
        extra = (
            f"<p>{escape(note)} Rust locates and decodes the unsigned pixels. "
            f"General FITS scope {times['prior']:.3f} ms. Default getdata scope "
            f"{times['plain']:.3f} ms.</p><pre>{escape(unsigned_code.setup(task))}</pre>"
        )
        yield item(title, detail, m, extra, 376, method=True)


def zscale_rows(groups, method):
    """Keep display limits in memory separate from complete file jobs."""
    for task, row in groups.items():
        file_job = row["sheet"]
        if method == file_job:
            continue
        title = "ZScale · FITS to PNG" if file_job else "ZScaleInterval.get_limits"
        detail = f"{row['title']} · {row['pixels']:,} pixels"
        target = "combo" if file_job else "current"
        score = row["scores"]["stock-" + target]
        ratio, lo, hi = score["paired"]
        times = row["times"]
        m = dict(
            stock=times["stock"],
            scoped=times[target],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits" if file_job else "accelerate_image_limits",
            second_scope="accelerate_image_limits" if file_job else None,
            call=zscale_code.operation(task),
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        manual = f"Hand-written NumPy slice with Astropy fitting {times['manual']:.3f} ms."
        if not zscale_stats.consistent(row["checks"]["manual"]):
            manual += " The manual control failed its repeat check."
        controls = (
            f" ZScale only {times['current']:.3f} ms. FITS only {times['prior']:.3f} ms."
            if file_job
            else ""
        )
        extra = (
            f"<p>{escape(zscale_code.description(task))} Rust selects samples and Astropy fits "
            f"the limits. {manual}{controls}</p><pre>{escape(zscale_code.setup(task))}</pre>"
        )
        yield item(title, detail, m, extra, 375, method=True)


def fits_open_rows(groups, method):
    """Compare the same open-once application in and out of the lazy HDU scope."""
    for task, row in groups.items():
        if method == (task in ("flags", "crop", "stack")):
            continue
        detail = f"{row['title']} · {row['count']} {row['unit']}"
        indices = ", ".join(map(str, row["indices"]))
        action = {
            "flags": "Count flags",
            "crop": "Write a cutout cube",
            "stack": "Sum and write",
            "tess_copy": "Copy science pixels",
        }.get(task, "Image and header" if task.endswith("_headers") else "Read images")
        title = f"fits.open · {action} · HDU {indices}"
        score = row["scores"]["stock-current"]
        ratio, lo, hi = score["paired"]
        times = row["times"]
        m = dict(
            stock=times["stock"],
            scoped=times["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits_open",
            call=open_code.operation(task),
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        setup = f"import rastropy\n{open_code.imports(task)}"
        note = open_code.description(task)
        if task in open_code.EXPORTS:
            setup += '\noutputs = iter(["original.fits", "accelerated.fits"])'
            note += " Choose two new output paths."
        extra = (
            f"<p>{escape(note)} The example uses fits.open once per file. "
            f"General FITS scope {times['prior']:.3f} ms. Separate Astropy getdata calls "
            f"{times['single']:.3f} ms. Separate Rastropy getdata calls "
            f"{times['direct']:.3f} ms.</p>"
            f"<pre>{escape(setup)}</pre>"
        )
        yield item(title, detail, m, extra, 374, method=True)


def fits_image_rows(groups, method):
    """Distinguish the mapped image from the time spent using the pixels."""
    for task, row in groups.items():
        if method == (task in ("flags", "crop", "stack")):
            continue
        detail = f"{row['title']} · {row['count']} {row['unit']}"
        call = image_code.operation(task)
        title = (
            call[1 : -len(" for path in paths]")]
            if call.startswith("[")
            else {
                "chips": "fits.getdata · ext=1 and ext=4",
                "flags": "fits.getdata · Count flags",
                "crop": "fits.getdata · Write a cutout cube",
                "stack": "fits.getdata · Add five frames and write",
            }[task]
        )
        score = row["scores"]["stock-current"]
        ratio, lo, hi = score["paired"]
        times = row["times"]
        m = dict(
            stock=times["stock"],
            scoped=times["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits_getdata",
            call=call,
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        setup = f"import rastropy\n{image_code.imports(task)}"
        note = image_code.description(task)
        if task in ("crop", "stack"):
            setup += '\noutputs = iter(["original.fits", "accelerated.fits"])'
            note += " Choose two new output paths."
        extra = (
            f"<p>{escape(note)} The general FITS scope took {times['prior']:.3f} ms. "
            "All approaches use the same warm local files.</p>"
            f"<pre>{escape(setup)}</pre>"
        )
        yield item(title, detail, m, extra, 373, method=True)


def summary_rows(groups, method):
    """Compare complete batches of fits.info calls, including the output operation."""
    for task, row in groups.items():
        if method == (task == "save"):
            continue
        detail = f"{row['title']} · {row['count']} files · {row['hdus']} HDUs"
        if task == "save":
            name = "fits.info · Write an inventory"
            detail = "56 files · 222 HDUs · 22,530 output bytes"
            fn, call = "save_report", "save_report(paths, next(outputs))"
            note = "Supply two new output paths. Include opening and closing each report."
        elif task.startswith("rows_"):
            name = "fits.info(path, output=False)"
            fn, call = "summaries", "summaries(paths)"
            note = "Keep one list of HDU tuples per file in path order."
        else:
            name = "fits.info(path)"
            fn, call = "display", "display(paths)"
            note = "Print each summary to captured stdout. Notebook drawing time is excluded."
        score = row["scores"]["stock-current"]
        ratio, lo, hi = score["paired"]
        times = row["times"]
        m = dict(
            stock=times["stock"],
            scoped=times["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits_info",
            call=call,
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        setup = f"import rastropy\nfrom examples.fits_file_inventory import {fn}"
        extra = (
            f"<p>{note} Rust extracts the fields needed for each summary. Astropy "
            f"assembles the output. With only Rust card splitting the task took "
            f"{times['prior']:.3f} ms. These timings cover metadata on warm local files.</p>"
            f"<pre>{escape(setup)}</pre>"
        )
        yield item(name, detail, m, extra, 372, method=True)


def metadata_rows(groups, method):
    """Keep getheader code the same and also show the one-open alternative."""
    for task, row in groups.items():
        if method != (row["unit"] == "headers"):
            continue
        fn = {"cos": "cos_inventory", "schema": "catalog_schemas"}.get(task, "header_pairs")
        setup = f"import rastropy\nfrom examples.fits_exposure_inventory import {fn}"
        if method:
            name = "fits.getheader(path) and fits.getheader(path, ext=1)"
            detail = f"{row['title']} · {row['count']} headers"
            note = "Each call returns a primary and a first-extension header per file."
        elif task == "cos":
            name = "Hubble COS · List exposures"
            detail = "2 associations · 8 exposures · 32 header reads"
            note = "Use the paths of both association tables with their raw exposures alongside."
        else:
            name = "Catalogs · Read column names and formats"
            detail = "Legacy Survey + SDSS · 4 files · 409 columns"
            note = "Both Astropy approaches open each catalog only once."
        score = row["scores"]["stock-current"]
        other = row["scores"]["once-current"]
        ratio, lo, hi = score["paired"]
        times = row["times"]
        m = dict(
            stock=times["stock"],
            scoped=times["current"],
            stable=score["stable"],
            ratio=ratio if score["stable"] else None,
            low=lo,
            high=hi,
            scope="accelerate_fits_getheader",
            call=f"{fn}(paths)",
            unstable_reason="Speedup withheld because a repeat check failed",
        )
        alternative = f"{other['paired'][0]:.2f}×" if other["stable"] else "withheld"
        extra = (
            f"<p>{note} Rust reads the requested header blocks and returns fresh Astropy "
            f"headers. Astropy fits.open once per file took {times['once']:.3f} ms. "
            f"Speedup against that version · {alternative}. "
            f"Accelerating only the card scan took {times['prior']:.3f} ms.</p>"
            f"<pre>{escape(setup)}\n# Alternative with fits.open\n"
            f"one_open = {fn}(paths, open_once=True)</pre>"
        )
        yield item(name, detail, m, extra, 370, method=True)


def keyword_rows(groups, method):
    """Match repeated getval calls, also giving the one-header Astropy alternative."""
    for task in ("detector",) if method else ("select", "groups"):
        row = groups[task]
        setup = "import rastropy\nfrom astropy.io import fits\n"
        if method:
            name = "fits.getval(path, 'DETECTOR')"
            call = '[fits.getval(p, "DETECTOR") for p in paths]'
            once = '[fits.getheader(p, do_not_scale_image_data=True)["DETECTOR"] for p in paths]'
        else:
            setup += f"from examples.jwst_exposure_groups import {task}\n"
            name = f"JWST · {row['title']}"
            call = f"{task}(paths)"
            once = f"{task}(paths, read_once=True)"
        for arm in ("current", "fixed"):
            score = row["scores"]["stock-" + arm]
            other = row["scores"]["once-" + arm]
            mid, lo, hi = score["paired"]
            fixed = arm == "fixed"
            m = dict(
                stock=row["times"]["stock"],
                scoped=row["times"][arm],
                stable=score["stable"],
                ratio=mid if score["stable"] else None,
                low=lo,
                high=hi,
                call=call,
                scope="accelerate_fits_getval",
                arguments="assume_immutable=True" if fixed else "",
                unstable_reason="Speedup withheld because a repeat check failed",
            )
            details = f"JWST NIRSpec · 15 files · {row['count']:,} lookups"
            policy = (
                "Reuse headers only if paths, contents and permissions stay fixed."
                if fixed
                else "Reread the primary header on every call."
            )
            relative = f"{other['paired'][0]:.2f}×" if other["stable"] else "withheld"
            extra = (
                f"<p>{policy} {row['rounds']} rounds on the same ordered list of paths. "
                f"Astropy reading each header once took {row['times']['once']:.3f} ms. "
                f"Rastropy speedup against that version · {relative}.</p>"
                f"<pre>{escape(setup)}\n# Alternative for unchanged files\n"
                f"one_read = {escape(once)}</pre>"
            )
            yield item(name, details, m, extra, 369, method=True)


def record_rows(groups, method):
    table = (
        "import rastropy\nfrom astropy.io import fits\nfrom astropy.table import Table\n\n"
        "def load(path):\n"
        "    rows = fits.getdata(path, 1, memmap=True)\n"
        "    return Table(rows)"
    )
    low = (
        "import rastropy\nfrom astropy.io import fits\n\n"
        "def keep(path):\n"
        "    hdus = fits.open(path, memmap=True)\n"
        "    try:\n"
        "        hdu = hdus[1]\n"
        "        hdu.data  # Load the mapped record\n"
        "        columns = hdu.columns\n"
        "    finally:\n"
        "        hdus.close()\n"
        "    return columns"
    )
    examples = {
        "catalog": (
            "SDSS · file to Table",
            "load(path)",
            table,
            "Read, copy and decode all fields including scope setup.",
        ),
        "table": (
            "Table(rows)",
            "Table(next(records))",
            table.split("def load")[0]
            + "records = iter([fits.getdata(path, 1, memmap=True) for _ in range(2)])",
            "Time only the constructor with fresh input records, including text conversion.",
        ),
        "retained": (
            "SDSS · file to FITS columns",
            "keep(path)",
            low,
            "Open, load the record, retain the raw column definitions and close.",
        ),
        "close": (
            "hdus.close()",
            "next(files).close()",
            low.split("def keep")[0] + "pair = [fits.open(path, memmap=True) for _ in range(2)]\n"
            "for hdus in pair:\n    hdus[1].data\n"
            "columns = [hdus[1].columns for hdus in pair]\n"
            "files = iter(pair)",
            "Time only close with column definitions retained. Each call returns None. "
            "Inspect the data on columns after both calls.",
        ),
    }
    for key in ("table", "close") if method else ("catalog", "retained"):
        name, call, setup, about = examples[key]
        for group in groups.values():
            row = group["clocks"][key]
            m = record_charts.for_chart(row)
            m["call"] = call
            details = f"SDSS {group['title']} · {group['size']:,} rows · {group['fields']} fields"
            _, lo, hi = row["control"]
            extra = (
                f"<p>{about} Each record holds {group['stride']:,} bytes with "
                f"{group['strings']} text fields.</p><p>{row['rounds']} paired rounds. "
                f"Astropy repeat interval [{lo:.6f}, {hi:.6f}]. "
            )
            if "copy" in row:
                m.update(scope="accelerate_table_records", second_scope="accelerate_fits_text")
                extra += f"Copy scope alone {row['times']['copies']:,.3f} ms."
            else:
                m.update(scope="accelerate_fits_close")
                _, left, right = row["native_repeat"]
                extra += f"Rust repeat interval [{left:.6f}, {right:.6f}]."
                m["unstable_reason"] = "Speedup withheld because a repeat check failed"
            extra += f"</p><pre>{escape(setup)}</pre>"
            yield item(name, details, m, extra, 367, method=True)


def distance_rows(groups, method):
    setup = (
        "from examples.sdss_cosmic_time import model, distances\nmodels = iter([model(), model()])"
    )
    captions = dict(
        lookback_time="Elapsed time since emission in Gyr.",
        comoving_distance="Line-of-sight comoving distance in Mpc.",
        absorption_distance="Dimensionless absorption path.",
        calculate="All three calculations, including the Hubble scales.",
        job="Read FITS, filter the spectra, construct the model, calculate and save all rows.",
    )
    for key in (
        ("lookback_time", "comoving_distance", "absorption_distance", "calculate")
        if method
        else ("job",)
    ):
        for g in groups.values():
            row = g["clocks"][key]
            paired = g["options"]["paired"]
            settings = f'field="{g["field"]}", paired={paired}, limit={g["options"]["limit"]}'
            if key == "job":
                name = "SDSS · distances from FITS"
                text = (
                    "from examples.sdss_cosmic_time import attach\n"
                    'outputs = iter(["stock.fits", "fast.fits"])\n'
                    f"options = dict({settings})"
                )
                call = "attach(path, next(outputs), **options)"
            else:
                name = "LambdaCDM." + key
                text = setup
                call = f"next(models).{key}(z)"
                if key == "calculate":
                    name = "LambdaCDM · three calculations"
                    call = "distances(next(models), z)"
            m = cosmology_charts.for_chart(row)
            m.update(scope="accelerate_curved_distances", call=call)
            detail = f"SDSS {g['title']} · {g['field']} · {g['size']:,} spectra"
            _, lo, hi = row["control"]
            extra = (
                f"<p>{captions[key]} Original LambdaCDM with H0 = 70, Ωm = 0.3, ΩΛ = 0.65 "
                f"and Tcmb0 = 2.7255 K. These spectra contain {g['distinct']:,} distinct "
                f"redshifts in (0, 6].</p><p>{row['rounds']} paired rounds. "
                f"Stock repeat interval [{lo:.3f}, {hi:.3f}].</p>"
            )
            if "after" in row:
                extra += (
                    "<p>Stock Astropy with separate grouping and restoration of row order "
                    f"took {row['times']['unique']:,.3f} ms.</p>"
                )
            extra += f"<pre>{escape(text)}</pre>"
            yield item(name, detail, m, extra, 366, method=True)


def motion_rows(groups, method):
    # One block for each prepared method example. The job processes the full file.
    lk = "from lightkurve.interact import _correct_with_proper_motion as correct"
    examples = {
        "motion": (
            "SkyCoord.apply_space_motion",
            "next(frames).apply_space_motion(new_obstime=target)",
            "Prepare two fresh frames to avoid a cached conversion. Astropy and ERFA still "
            "handle time scales, warnings and propagation. Use degrees, mas/yr and TCB epochs.",
            "from examples.gaia_motion import catalog\n"
            "frames = iter([catalog(ra, dec, pmra, pmdec, start) for _ in range(2)])",
        ),
        "basis": (
            "UnitSphericalRepresentation.represent_as",
            "stars.data.represent_as(*pair)",
            "Project positions and proper motions for ERFA. This inner step keeps the epoch.",
            "from astropy.coordinates import SphericalRepresentation, SphericalDifferential\n"
            "pair = (SphericalRepresentation, SphericalDifferential)",
        ),
        "helper": (
            "Lightkurve · correct RA and Dec",
            "correct(ra, dec, pmra, pmdec, start, target)",
            "The Lightkurve 2.6.0 sky overlay helper creates SkyCoord, advances the positions "
            "and returns angles with a correction flag. No distance is supplied.",
            lk,
        ),
        "job": (
            "Gaia · FITS → FITS",
            "advance(path, next(outputs), correct=correct)",
            "Read all blocks, apply Lightkurve 2.6.0’s correction, write source IDs and positions "
            "in the original order. Use the prepared input and fresh output names.",
            lk + "\nfrom examples.gaia_motion import advance\n"
            'outputs = iter(["stock.fits", "fast.fits"])',
        ),
    }
    for key in ("motion", "basis", "helper") if method else ("job",):
        name, call, caption, setup = examples[key]
        for group in groups.values():
            row = group["clocks"][key]
            m = motion_charts.for_chart(row)
            m.update(scope="accelerate_space_motion", call=call)
            blocks = group["blocks"]
            count = f"{blocks} block" + ("s" if blocks > 1 else "")
            detail = f"Gaia DR3 · {group['size']:,} stars · {count}"
            _, lo, hi = row["control"]
            extra = (
                f"<p>{caption}</p><p>J2016 → J2025 TCB. Times cover {count}, "
                f"up to 131,072 rows per block. {row['rounds']} paired rounds. "
                f"Stock repeat interval [{lo:.3f}, {hi:.3f}].</p><pre>{escape(setup)}</pre>"
            )
            yield item(name, detail, m, extra, 365, method=True)


def ft2_rows(groups, method):
    for dataset in groups.values():
        key = "close" if method else "job"
        row = dataset["clocks"][key]
        m = ft2_pair(row, "close" if method else "both")
        detail = f"Fermi {dataset['sample']} · {dataset['size']:,} rows"
        _, low, high = row["control"]
        extra = (
            f"<p>{row['rounds']} paired rounds. "
            f"Astropy repeat interval [{low:.3f}, {high:.3f}].</p>"
        )
        if method:
            name = "HDUList.close"
            m.update(scope="accelerate_fits_close", call="next(opened).close()")
            extra += (
                "<p>Close two independent copies of the same open file in turn. Both calls "
                "return None. Compare the 31 retained arrays in columns. The chart sums only "
                "the close calls over the input files.</p>"
                "<pre>from astropy.io import fits\n"
                "files = [fits.open(path, memmap=True) for _ in range(2)]\n"
                "columns = []\n"
                "for hdus in files:\n"
                "    hdu = hdus['SC_DATA']\n"
                "    _ = len(hdu.data)\n"
                "    columns.append(hdu.columns)\n"
                "opened = iter(files)</pre>"
            )
        else:
            name = "FITS → FITS · both scopes"
            m.update(
                scope="accelerate_geodetic",
                second_scope="accelerate_fits_close",
                call="track(paths, next(outputs))",
            )
            extra += (
                "<p>Read all intervals, copy the surviving FITS columns, convert to Earth-fixed "
                "coordinates and write a new table. Use two fresh output paths.</p>"
                "<pre>from examples.fermi_earth import track\n"
                'outputs = iter(["stock.fits", "fast.fits"])</pre>'
            )
        yield item(name, detail, m, extra, 364, method=True)


def earth_rows(groups, method):
    for tier, group in groups.items():
        for clock, row in group.items():
            if (clock == "job") == method:
                continue
            m = earth_pair(row)
            m.update(call=row["call"], scope="accelerate_geodetic", microseconds=True)
            _, low, high = row["control"]
            name = row["name"]
            detail = f"{row['sample']} · {row['detail']}"
            if clock in ("call", "vector"):
                name = "EarthLocation.from_geodetic"
                if tier == "sites":
                    detail = f"Observatories · {row['name']}"
            extra = (
                f"<p>{row['info']} {row['rounds']} paired rounds. "
                f"Astropy repeat interval [{low:.3f}, {high:.3f}].</p>"
                f"<p>{row['imports']}</p>"
            )
            if clock == "job":
                ext = "ecsv" if tier == "sites" else "fits"
                m["call"] = row["call"].replace("destination", "next(outputs)")
                extra += (
                    f'<p>Use outputs = iter(["original.{ext}", "fast.{ext}"]) with new paths.</p>'
                )
            yield item(name, detail, m, extra, 363, method=True)


def stack_rows(groups, method):
    for records in groups.values():
        for r in records:
            if (r["clock"] == "stack") != method:
                continue
            m = stack_pair(r)
            m.update(call=r["call"], scope="accelerate_hstack")
            _, low, high = r["control"]
            detail = f"Legacy Surveys DR9 · {r['detail']}"
            extra = (
                f"<p>{r['info']} The example checks the row IDs before stacking. "
                f"{r['rounds']} paired rounds. Stock repeat interval [{low:.3f}, {high:.3f}].</p>"
            )
            if not method:
                m["call"] = r["call"].replace("destination", "next(outputs)")
                extra += (
                    "<p>Import catalog from examples/legacy_photoz.py. "
                    'Set outputs = iter(["original.fits", "fast.fits"]) with two new paths.</p>'
                )
            yield item(r["name"], detail, m, extra, 362, method=True)


def angle_rows(groups, method):
    for key, records in groups.items():
        if (key == "catalog") == method:
            continue
        for r in records:
            m = angle_pair(r)
            m.update(call=r["call"], scope="accelerate_angle_lists")
            name = r["call"] if method else "Read positions → 2° search → FITS"
            detail = f"ZTF DR24 · {r['detail']}"
            _, low, high = r["control"]
            extra = (
                f"<p>{r['info']} Stock Astropy with arrays took "
                f"{r['times']['array']:,.3f} ms. That version changes the input code. "
                f"{r['rounds']} paired rounds. Stock repeat interval [{low:.3f}, {high:.3f}].</p>"
            )
            yield item(name, detail, m, extra, 361, method=method)


def pixel_rows(groups, method):
    for key, rows in groups.items():
        if (key == "bass") == method:
            continue
        for r in rows:
            m = pixel_pair(r)
            m.update(call=r["call"], scope="accelerate_wcs_axes", microseconds=True)
            _, low, high = r["control"]
            if method:
                name = r["call"]
                prior = r["times"]["copies"]
                time = f"{1000 * prior:.2f} µs" if prior < 1 else f"{prior:.3f} ms"
                alt = f"The earlier copy scope took {time}. 24 paired batches."
            else:
                name = "Read CCD records → projected sizes → FITS"
                alt = (
                    f"Direct NumPy took {r['times']['array']:.3f} ms. It skips WCS construction "
                    "and validation and requires a code change. 12 paired jobs."
                )
            detail = f"{pixel_charts.SAMPLE[key]} · {r['detail']}"
            extra = f"<p>{r['info']} {alt} Stock repeat interval [{low:.3f}, {high:.3f}].</p>"
            yield item(name, detail, m, extra, 360, method=method)


def astropy_rows(method):
    cases, scopes = (METHODS, METHOD_SCOPES) if method else (FILES, FILE_SCOPES)
    for name, detail, study, case in cases:
        m = measurements(study, case, scopes=scopes)
        notes = METHOD_NOTES if method else FILE_NOTES
        yield item(name, detail, m, f"<p>{notes[case]}</p>", study, method=method)


def jackknife_rows(method):
    """The largest file job and its mean already appear in the survey overview."""
    for size, (n, bins, prepared, _) in jackknife.SIZES.items():
        cases = jackknife.results(jackknife.read(size))
        for case, row in cases.items():
            if (case == "survey") == method or (size == "super" and case in {"survey", "mean"}):
                continue
            m = jackknife.for_chart(row)
            m["scope"] = "accelerate_jackknife"
            if method:
                name = f"stats.jackknife_stats(x, np.{case})"
                detail = f"SDSS · {prepared:,} prepared residuals"
                note = {
                    "std": "Rust computes up to eight variances at once. NumPy takes square roots.",
                    "median": "Rust selects the central ranks once for all omissions.",
                    "mean": METHOD_NOTES["mean"],
                }[case]
            else:
                name = "SDSS jackknife estimates"
                detail = f"{n:,} spectra → {bins} " + ("bin" if bins == 1 else "bins")
                note = FILE_NOTES["survey"]
            _, lo, hi = row["control"]
            extra = (
                f"<p>{note} The earlier Rust build took {m['previous']:,.3f} ms. "
                f"Stock repeat interval [{lo:.3f}, {hi:.3f}]. Python was already running.</p>"
            )
            yield item(name, detail, m, extra, 359, method=method)


def script_rows():
    for label, detail, m in sdss_scripts.rows():
        tier = m["tier"]
        options = " ".join("--scope " + s for s in m["scopes"])
        m["scope"] = "accelerate_" + m["scopes"][0].replace("-", "_")
        if tier == "maps":
            m["second_scope"] = "accelerate_fits_header_edits"
            args = 'examples/sdss_redshift_maps.py "$PWD/Superset_DR12Q.fits" maps'
        else:
            args = (
                f'examples/sdss_jackknife.py "$PWD/Superset_DR12Q.fits" sample.ecsv --tier {tier}'
            )
        _, low, high = m["control"]
        extra = (
            f"<p>Each visit includes imports, I/O and shutdown. Rust calls during warmup "
            f"{m['calls']}. Stock repeat interval [{low:.3f}, {high:.3f}]. "
            "Run in the locked environment with a fresh output name for each command.</p>"
            f'<pre class="stock">python {escape(args)}</pre>'
            f'<pre class="fast">python -m rastropy {options} {escape(args)}</pre>'
        )
        yield item(label, f"SDSS · Python launch to exit · {detail}", m, extra, 358)


def catalog_rows():
    for key, group in indexing.panels(indexing.report.load()).items():
        for m in group["rows"]:
            detail = f"SDSS DR7 · name index · {m['name']} · {m['caption']}"
            if key == "index":
                name = 'table.add_index("name")'
                m.update(scope="accelerate_column_sort", call='next(tables).add_index("name")')
                note = (
                    "Use tables = iter([Table.read(path), Table.read(path)]) before timing. "
                    "Each call builds an index in place and returns None. "
                )
                if m["size"] == "redshift":
                    note += "The bounded sort declined. Astropy computed the order."
                else:
                    note += "Rust orders the fixed-width names. Astropy attaches the index."
            elif key == "selection":
                name = "table.loc[names]"
                m.update(scope="accelerate_index_lookup", second_scope="accelerate_indexed_slicing")
                note = "Select all requested rows after building the name index."
            else:
                name = "FITS to FITS"
                m.update(
                    scope="accelerate_column_sort",
                    second_scope="accelerate_index_lookup",
                    third_scope="accelerate_indexed_slicing",
                    fourth_scope="accelerate_fits_tables",
                )
                note = "Read the table, index names, select in redshift order and export."
            extra = (
                f"<p>{note} With all the same scopes except column sorting this stage "
                f"took {m['previous']:,.3f} ms. Stock repeat interval "
                f"[{m['control'][1]:.5f}, {m['control'][2]:.5f}].</p>"
            )
            yield item(name, detail, m, extra, 350, method=key != "job")
    groups = list(direct.panels(direct.study.load()))
    for panel in groups:
        for m in panel["rows"]:
            select = m["operation"] == "selection"
            m["scope"] = "accelerate_index_lookup"
            m["second_scope"] = "accelerate_indexed_slicing"
            if not select:
                m["third_scope"] = "accelerate_fits_tables"
            detail = "quasar name" if m["key"] == "names" else "source row ID"
            extra = (
                f"<p>{m['detail']}. Rust passes the matching positions directly to slicing. "
                f"With a Python list (direct=False) this took {m['previous']:,.3f} ms. "
                f"Stock repeat interval [{m['control'][1]:.3f}, {m['control'][2]:.3f}].</p>"
            )
            yield item(
                m["label"],
                f"SDSS DR7 · direct loc · {detail} · {panel['name']}",
                m,
                extra,
                348,
                method=select,
            )
    for panel in groups:
        for m in panel["controls"]:
            m.update(
                scope="accelerate_index_lookup",
                second_scope="accelerate_indexed_slicing",
                report_file="ORDER-RESULTS.md",
            )
            detail = f"SDSS DR7 · ID byte order · {panel['name']} · {m['label']}"
            extra = (
                f"<p>{m['detail']}. Only selection on a prepared index is timed. "
                "Native and FITS refer to the byte order of the row ID column. "
                f"The list version took {m['previous']:,.3f} ms. "
                f"Stock repeat interval [{m['control'][1]:.3f}, {m['control'][2]:.3f}].</p>"
            )
            yield item("table.loc[ids]", detail, m, extra, 348, method=True)
    jobs = packed.load()
    for size, n in packed.SIZES.items():
        for m in packed.rows(jobs, size, tasks=("gather", "selection", "fits job")):
            key = m["operation"]
            single = key == "gather"
            label = "table[positions]" if single else m["label"]
            if single:
                m["scope"] = "accelerate_indexed_slicing"
            else:
                m["scope"] = "accelerate_index_lookup"
                m["second_scope"] = "accelerate_indexed_slicing"
            if key == "fits job":
                m["third_scope"] = "accelerate_fits_tables"
            work = {
                "gather": "Collect rows from a list and update the copied index.",
                "selection": "Look up names, collect rows and update the copied index.",
                "fits job": "Read FITS, build the index, select by name and write FITS.",
            }[key]
            extra = (
                f"<p>{work} Rust copies whole records and separates the fields. "
                f"With column-by-column gathering (records=False) this took "
                f"{m['previous']:,.3f} ms. "
                f"Stock repeat interval [{m['control'][1]:.3f}, {m['control'][2]:.3f}].</p>"
            )
            yield item(label, f"SDSS DR7 · packed rows · {n:,} rows", m, extra, 347, method=single)
    latest = dense.load()
    for size, n in dense.SIZES.items():
        for m in dense.rows(latest, size):
            key = m["operation"]
            if key == "gather":
                continue
            single = key == "positions"
            m["scope"] = "accelerate_index_lookup"
            if not single:
                m["second_scope"] = "accelerate_indexed_slicing"
                m["second_arguments"] = "records=False"
            label = "table.loc_indices[names]" if single else m["label"]
            work = {
                "positions": "Find row numbers in an existing index.",
                "selection": "Find row numbers and return the rows with their index.",
                "fits job": "Read FITS, build the index, select by name and write FITS.",
            }[key]
            extra = (
                f"<p>{work} Rust groups matching names once per call. With ordered search "
                f"(dense_names=False) this took {m['previous']:,.3f} ms. "
                f"Stock repeat interval [{m['control'][1]:.3f}, {m['control'][2]:.3f}].</p>"
            )
            yield item(
                label, f"SDSS DR7 · grouped names · {n:,} rows", m, extra, 345, method=single
            )
    gathered = gathers.load()
    for size, n in gathers.SIZES.items():
        for m in gathers.rows(gathered, size)[1:]:
            single = m["operation"] == "gather"
            m["scope"] = "accelerate_indexed_slicing"
            m["arguments"] = "records=False"
            if not single:
                m["second_scope"] = "accelerate_index_lookup"
                m["second_arguments"] = "dense_names=False"
            label = "table[positions]" if single else m["label"]
            notes = {
                "gather": "Gather the rows and copy their index from a list of positions.",
                "selection": "Use the earlier ordered name search and gather rows.",
                "fits job": "Read, index, use the ordered search, gather and write FITS.",
            }
            extra = (
                f"<p>{notes[m['operation']]} The ordered lookup scope alone took "
                f"{m['previous']:,.3f} ms "
                f"for this task. With an explicit array it took {m['baseline']:,.3f} ms. "
                f"Stock repeat interval [{m['control'][1]:.3f}, {m['control'][2]:.3f}].</p>"
            )
            yield item(
                label, f"SDSS · prior gather study · {n:,} rows", m, extra, 336, method=single
            )
    visits = names.load()
    for size, n in names.SIZES.items():
        for m in names.rows(visits, size):
            # Reproduce the older algorithm under the current defaults.
            m["arguments"] = "dense_names=False"
            left, right = m["repeat_interval"]
            extra = (
                f"<p>{m['work']} Only the search uses Rust. Each later time includes "
                "the preceding step. Each target returns "
                f"{'five bands' if size == 'super' else 'one band'}. "
                f"Stock repeat interval [{left:.3f}, {right:.3f}].</p>"
            )
            label = m["call"] or (
                "Gather by name" if m["operation"] == "selection" else "FITS by name"
            )
            yield item(
                label,
                f"SDSS · prior search study · {n:,} rows",
                m,
                extra,
                335,
                method=bool(m["call"]),
            )
    jobs = catalogs.load()
    for size, n in catalogs.SIZES.items():
        for m in catalogs.rows(jobs, size):
            left, right = m["repeat_interval"]
            extra = (
                f"<p>{m['work']} Six run orders twice on each of four hosts. "
                f"Stock repeat interval [{left:.3f}, {right:.3f}].</p>"
            )
            yield item(m["label"], f"SDSS DR7 · {n:,} rows", m, extra, 334, method=bool(m["call"]))


def name_compare():
    jobs = names.load()
    groups = []
    for size, n in names.SIZES.items():
        count = jobs[0][size]["info"]["requests"]
        bands = "five bands" if size == "super" else "one band"
        captions = (
            f"{count:,} quasar names",
            f"Lookup plus {n:,} rows",
            "Read, index, select, write",
        )
        rows = [
            dict(m, input=f"SDSS · {caption}")
            for m, caption in zip(names.rows(jobs, size), captions, strict=True)
        ]
        groups.append(
            dict(
                name=f"{n:,} rows",
                rows=rows,
                code=example("table.loc_indices[names]", {}, "accelerate_index_lookup()"),
                note=f"Each quasar contributes {bands}. Rust finds the matches in one call. "
                "Astropy gathers the rows and writes the file. Each time includes earlier steps.",
            )
        )
    return comparison_page(groups, "All four hosts contribute equally.").replace(
        "paired runs on one CPU", "48 paired rounds, one CPU per host"
    )


def catalog_compare():
    jobs = catalogs.load()
    captions = (
        "Prepared Row list",
        "Read, sort, rebuild, write",
        "Prepared records",
        "Prepared records",
    )
    groups = []
    for size, n in catalogs.SIZES.items():
        rows = [
            dict(m, input=f"SDSS · {caption}")
            for m, caption in zip(catalogs.rows(jobs, size), captions, strict=True)
        ]
        bands = (
            "Five bands on 105,783 quasars."
            if size == "super"
            else "One g-band measurement per quasar."
        )
        groups.append(
            dict(
                name=f"{n:,} rows",
                rows=rows,
                code=example("Table(rows=rows)", {}, "accelerate_table_rows()"),
                note=f"{bands} The FITS job contains the first call. The last two calls use "
                "the same values as tuples or dictionaries. For tuples, also pass names=names.",
            )
        )
    return comparison_page(groups, "Each size includes all four hosts.").replace(
        "paired runs on one CPU", "48 paired rounds, one CPU per host"
    )


def bootstrap_rows():
    data = {tier: bootstrap_measurements(tier) for tier in SIZES}
    for case in ("std", "mean", "median", "survey"):
        for metrics in data.values():
            m = metrics[case]
            if case == "survey":
                label = STATS[case]
                extra = "<p>Read SDSS spectra, bootstrap 1,000 medians per bin and export ECSV.</p>"
            else:
                label = f"bootstrap · np.{case}"
                m["call"] = f"stats.bootstrap(x, bootnum=10000, bootfunc=np.{case})"
                extra = "<p>Start both calls from the same NumPy random state.</p>"
            left, right = m["repeat_interval"]
            extra += f"<p>Vectorized NumPy took {m['numpy']:,.3f} ms. "
            if m["stable"]:
                extra += f"NumPy / Rastropy {interval(m['vector'])}. "
            extra += f"Stock repeat interval [{left:.4f}, {right:.4f}].</p>"
            yield item(label, m["detail"], m, extra, 319, method=case != "survey")


def fits_rows():
    """Compare the same operations as the standalone FITS figures."""
    calls = {
        "strip": (
            "next(headers).strip()",
            "Start with two identical fresh headers. "
            "Both calls mutate one header in place and return None.",
        ),
        "primary": (
            "fits.PrimaryHDU(image, header=template)",
            "Both return a primary image HDU. Rust copies cards and removes "
            "table structure in one compaction.",
        ),
        "maps": (
            "write_maps(path, next(outputs))",
            "Read the catalog and write 20 sky maps. Pass two unused output directories. "
            "The job includes entering and exiting both scopes.",
        ),
    }
    for tier, clocks in sdss_maps.results().items():
        _, _, _, rows, cols, cards, _ = sdss_maps.INPUTS[tier]
        for key, r in clocks.items():
            name, note = calls[key]
            ratio, lo, hi = r["stock"]
            stable = r["decision"] != "Unstable"
            times = r["times"]
            m = dict(
                stock=1000 * times["stock"],
                scoped=1000 * times["current"],
                low=lo,
                high=hi,
                stable=stable,
                ratio=ratio if stable else None,
                scope="accelerate_fits_header_copies",
                second_scope="accelerate_fits_header_edits",
                note={
                    "Unstable": "Noisy repeat",
                    "Inconclusive": "No clear gain",
                    "Slower": "Slower",
                }.get(r["decision"], ""),
            )
            detail = f"SDSS {sdss_maps.NAMES[tier]} · {rows:,} rows · {cols} fields · {cards} cards"
            left, right = r["control"][1:]
            extra = (
                f"<p>{note} With header copies alone the time was "
                f"{1000 * times['previous']:,.3f} ms. Stock repeat interval "
                f"[{left:.3f}, {right:.3f}].</p>"
            )
            yield item(name, detail, m, extra, 357, method=True)
    groups = table_io.panels(table_io.report.load(), table_io.survey_report.load())
    for key, panel in groups.items():
        for m in panel["rows"]:
            m["scope"] = "accelerate_fits_tables"
            detail = f"SDSS DR7 · table I/O · {m['name']} · {m['caption']}"
            previous = ""
            if key != "survey":
                previous = f" With prior settings this took {m['previous']:,.3f} ms."
            if key == "job":
                name = "FITS to FITS"
                if m["size"] == "stress":
                    note = "Read and rewrite eight repetitions of the same five-band records."
                else:
                    m["second_scope"] = "accelerate_index_lookup"
                    m["third_scope"] = "accelerate_indexed_slicing"
                    note = "Read, build a name index, select in redshift order and write."
            elif key == "write":
                name = "rows.write(path)"
                note = (
                    "Rust packs each field. Only the parent record handles cleanup. "
                    "Use a fresh file path for each call. Both return None."
                )
            else:
                name = "Table.read(path)"
                note = "Rust checks that no field needs a missing-value mask."
                if key == "survey":
                    m["report_file"] = "SURVEY-RESULTS.md"
                    detail = f"{m['name']} · table I/O · {m['caption']}"
                    note += " Each column matched the bytes at the source file offsets."
            left, right = m["control"][1:]
            extra = f"<p>{note}{previous} Stock repeat interval [{left:.3f}, {right:.3f}].</p>"
            yield item(name, detail, m, extra, 349, method=key != "job")
    groups = writer.panels(writer.report.load())
    for key, group in groups.items():
        output = key == "write"
        for m in group["rows"]:
            m["scope"] = "accelerate_fits_tables"
            if output:
                label = "rows.write(path)"
                note = "Write a prepared table to a fresh FITS file. The call returns None."
            else:
                label = "FITS to FITS"
                note = (
                    "Read, index, select and write FITS. Both Rust configurations use "
                    "accelerate_index_lookup() and accelerate_indexed_slicing(records=False). "
                    f"Without the new writer the job took {m['previous']:,.3f} ms."
                )
            detail = f"SDSS DR7 · {m['name']}"
            if m["size"] == "stress":
                detail += " · repeated data"
            left, right = m["control"][1:]
            extra = (
                f"<p>{note} {m['caption']}. Rust packs fixed records. Astropy writes the "
                f"header and file. Stock repeat interval [{left:.3f}, {right:.3f}].</p>"
            )
            yield item(label, detail, m, extra, 346, method=output)
    for key, rows in (fits.panels(False) | fits.panels(True)).items():
        if key == "kepler":
            continue  # The project panel already includes the entire notebook.
        for i, row in enumerate(rows):
            table = key == "tables"
            isolated = table and i == 0
            if table:
                name = "tuple(card)" if isolated else "Table.read()"
                detail = row["detail"] if isolated else row["name"] + " · " + row["detail"]
                scope = "accelerate_fits_cards"
                call = (
                    "list(map(tuple, cards))"
                    if isolated
                    else "[Table.read(p, hdu=1) for p in paths]"
                )
                note = (
                    "Unpack prepared, unparsed cards. Rust parses supported scalar fields. "
                    "Python handles cached reads."
                    if isolated
                    else "Read every column, unit and mask from the original files."
                )
                note += (
                    " Both Rastropy runs include FITS and unit parsing. Current adds card indexing."
                )
            else:
                name = fits.EXPORT[key]
                detail = row["name"] + " · " + row["detail"]
                scope = "accelerate_fits_header_copies"
                call = {
                    "copy": "[ccd.header.copy() for ccd in frames]",
                    "hdu": "[ccd.to_hdu() for ccd in frames]",
                    "pipeline": "[roundtrip(path) for path in files]",
                }[key]
                note = {
                    "copy": "Index the keywords in order with a fresh card for each occurrence.",
                    "hdu": "Build the HDU list in memory. The science array remains shared.",
                    "pipeline": "Read FITS, write to memory and check pixels and checksums. "
                    "Both Rastropy runs include FITS I/O. Current adds header copies. "
                    "Use roundtrip from benchmarks/lfc_fits.py.",
                }[key]
            ratio, low, high = row["stock"]
            m = dict(
                scope=scope,
                stock=row["times"][0] * 1000,
                scoped=row["times"][3] * 1000,
                stable=row["stable"],
                ratio=ratio if row["stable"] else None,
                low=low,
                high=high,
                note={"Inconclusive": "No clear gain", "Slower": "Slower"}.get(row["decision"]),
            )
            previous = (
                f"Prior settings took {1000 * row['times'][2]:,.3f} ms. "
                if table or key == "pipeline"
                else ""
            )
            _, left, right = row["control"]
            extra = f"<p>{note} {previous}Stock repeat interval [{left:.3f}, {right:.3f}].</p>"
            context = scope + "()"
            if table:
                context = (
                    "accelerate_unit_parsing(), rastropy.accelerate_fits(), rastropy." + context
                )
            elif key == "pipeline":
                context = "accelerate_fits(), rastropy." + context
            code = example(name, {"call": call}, context)
            extra += f"<pre><code>{escape(code)}</code></pre>"
            yield item(name, detail, m, extra, 339 if table else 340)


def quantity_rows(task):
    for r in quantities.rows():
        if r["task"] != task:
            continue
        base, _, prior, current, array = r["times"]
        ratio, low, high = r["stock"]
        method = task == "collect"
        result = dict(
            scope="accelerate_quantities",
            call="u.Quantity(points, unit=u.rad)",
            stock=base,
            scoped=current,
            ratio=ratio if r["stable"] else None,
            stable=r["stable"],
            low=low,
            high=high,
        )
        note = (
            "Start with one degree Quantity per position. Rust collects the pairs. "
            "Astropy converts them to radians."
            if method
            else "Read ZTF Parquet, make one Quantity per position, collect in radians, then "
            "use SkyCoord to convert from ICRS to Galactic coordinates."
        )
        control = (
            "Use degrees.to(u.rad) when the data already form a single Quantity."
            if method
            else "The array control skips creating individual Quantity objects."
        )
        extra = (
            f"<p>{note} Prior Rastropy took {prior:,.3f} ms. The vectorized Astropy "
            f"control took {array:,.4f} ms. {control}</p>"
        )
        name = "u.Quantity(points, unit=u.rad)" if method else "Galactic catalog · collection only"
        yield item(name, f"ZTF DR24 · {r['n']:,} positions", result, extra, 342, method=method)


def iteration_rows(task):
    method = task == "iteration"
    for r in iteration.rows():
        if r["task"] != task:
            continue
        base, _, prior, current, *control = r["times"]
        ratio, low, high = r["stock"]
        name = "list(degrees)" if method else "Galactic catalog · iteration and collection"
        note = (
            "Build a list of sky positions from a two-column Quantity. Rust checks the unit "
            "on each step. NumPy returns a view that shares the original storage."
            if method
            else "Read Parquet, iterate over position pairs, combine them in radians and "
            "transform to Galactic coordinates. The scope covers both iteration and collection. "
            f"Vectorized Astropy skipped the list and took {control[0]:,.3f} ms."
        )
        result = dict(
            scope="accelerate_quantities",
            call="list(degrees)",
            stock=base,
            scoped=current,
            ratio=ratio if r["stable"] else None,
            stable=r["stable"],
            low=low,
            high=high,
        )
        extra = f"<p>{note} Prior Rastropy took {prior:,.3f} ms.</p>"
        yield item(name, f"ZTF DR24 · {r['n']:,} positions", result, extra, 343, method=method)


def wcs_rows():
    for n, values in wcs.scales():
        base, _, prior, current = values["times"]
        ratio, lo, hi = values["stock"]
        active = values["stable"]
        result = dict(
            scope="accelerate_wcs_copies",
            call="[w.deepcopy() for w in systems]",
            stock=1000 * base,
            scoped=1000 * current,
            low=lo,
            high=hi,
            ratio=ratio if active else None,
            stable=active,
        )
        note = (
            f"<p>Repeat this call {n // 4:,} times on four H.E.S.S. counts maps. "
            "Astropy copies the sky coordinate metadata in Python. Rust copies the cached "
            "components and preserves shared references. Astropy copies the projection. "
            f"The earlier accelerate_frame_copies() scope took {prior * 1000:,.3f} ms. "
            f"Stock repeat interval {wcs.interval(values['control'])}.</p>"
        )
        yield item(
            "WCS.deepcopy()", f"{n:,} copies · 4 projections", result, note, 341, method=True
        )


def map_rows():
    for n, values in maps.scales():
        base, _, prior, current = values["times"]
        ratio, lo, hi = values["stock"]
        result = dict(
            scope="accelerate_gammapy_regions",
            arguments="maps=True",
            stock=1000 * base,
            scoped=1000 * current,
            low=lo,
            high=hi,
            ratio=ratio if values["stable"] else None,
            stable=values["stable"],
        )
        note = (
            f"<p>Copy four H.E.S.S. count maps {n // 4:,} times each. "
            "Gammapy calls Python deepcopy. Rust copies the sky region and energy axis. "
            "Both copy scopes are active. With WCS and region slicing alone, "
            f"the same batch took {prior * 1000:,.3f} ms. "
            f"Stock repeat interval {maps.interval(values['control'])}.</p>"
            "<pre><code>original = [m.copy() for m in systems]\n"
            "with rastropy.accelerate_gammapy_regions(maps=True), "
            "rastropy.accelerate_wcs_copies():\n"
            "    accelerated = [m.copy() for m in systems]</code></pre>"
        )
        yield item("RegionNDMap.copy()", f"Gammapy · {n:,} copies · 4 maps", result, note, 344)


def minuit_rows():
    for n, values in minuit.scales():
        base, _, prior, current = values["times"]
        ratio, lo, hi = values["stock"]
        result = dict(
            scope="accelerate_gammapy_covariance",
            arguments="shared_model=True",
            second_scope="accelerate_gammapy_fits",
            second_arguments="minuit_batch=True",
            call="fit.optimize(datasets=spectra)",
            stock=1000 * base,
            scoped=1000 * current,
            low=lo,
            high=hi,
            ratio=ratio if values["stable"] else None,
            stable=values["stable"],
        )
        source = "four H.E.S.S. observations"
        if n > 4:
            source += f" repeated {n // 4} times"
        note = (
            f"<p>Fit one normalization to {source}. Use a fresh fit and spectra for each call. "
            "Gammapy evaluates each observation separately. Rastropy batches observations "
            "in Rust at each eligible trial value. Minuit still chooses the next value. "
            f"Earlier WStat and covariance scopes took {prior * 1000:,.3f} ms. "
            f"Stock repeat interval {minuit.interval(values['control'])}.</p>"
        )
        yield item(
            "Fit.optimize()", f"Gammapy · {n} spectra · 27 bins", result, note, 351, method=True
        )


def project_rows():
    for m in projects():
        name = m["name"]
        description = DETAILS.get(name, "")
        extra = (
            f"<p>{description} {m['rounds']} paired rounds. "
            f"Original / repeat {m['control']:.3f}× [{m['left']:.3f}, {m['right']:.3f}].</p>"
        )
        if name == "Gammapy":
            extra += (
                "<p>These are the copy settings used during energy selection.</p>"
                "<pre><code>original = datasets.slice_by_energy(low, high)\n"
                "with rastropy.accelerate_gammapy_regions(maps=True), "
                "rastropy.accelerate_wcs_copies():\n"
                "    accelerated = datasets.slice_by_energy(low, high)</code></pre>"
            )
        if name == "Lightkurve":
            extra += (
                "<p>To try just the legend search, use a scatter plot with an automatic "
                "legend. For the full notebook keep the scope open through each draw.</p>"
                "<pre><code>original = ax.get_legend().get_window_extent()\n"
                "with rastropy.accelerate_plot_legends():\n"
                "    accelerated = ax.get_legend().get_window_extent()</code></pre>"
            )
        if name == "reproject":
            call = "reproject_interp((image, detector), target, shape_out=shape)"
            extra += (
                "<p>One projection. Keep both WCS scopes open across passes. "
                "Wrap plot exports in accelerate_image_rendering(fused=True).</p>"
                f"<pre><code>original = {call}\n"
                "with rastropy.accelerate_wcs_headers(), rastropy.accelerate_pixel_mappings("
                "reproject=True, workers=1, max_bytes=256 * 2**20, bounded_roundtrip=True):\n"
                f"    accelerated = {call}</code></pre>"
            )
        yield item(name, m["detail"], m, extra, m["study"])


def transit_rows():
    for task in transits.COUNTS:
        label = "ZTF field 558" if task == "ztf" else "ZTF white dwarf candidates"
        package = "benchmarks.transit_survey" if task == "ztf" else "examples.short_transits"
        for row in transits.samples(task):
            speed, lo, hi = row["stock"]
            stable = row["decision"] != "Unstable"
            m = dict(
                stock=1000 * row["times"]["stock"],
                scoped=1000 * row["times"]["current"],
                ratio=speed if stable else None,
                low=lo,
                high=hi,
                stable=stable,
                scope="accelerate_transit_search",
                arguments="workers=1",
                call="search(curves)",
            )
            if row["decision"] == "Inconclusive":
                m["note"] = "No clear gain"
            info = (
                f"<p>{label}. Import search from {package}. Each batch converts magnitudes "
                "to flux and calls BoxLeastSquares.power, transit_mask and model. "
                "Selected curves start in memory. "
                f"Prior Rastropy took {1000 * row['times']['previous']:,.3f} ms. "
                f"Stock / repeat {transits.interval(row['control'])}.</p>"
            )
            yield item("ZTF transits · " + row["name"], row["detail"], m, info, 355, method=True)


def scatter_rows():
    for section in ("callback", "total", "kepler"):
        for label, detail, m in scatter_measurements(section):
            if section == "kepler":
                name = "Kepler · " + label
                m["scope"] = "accelerate_downsampling"
                m["call"] = (
                    "aggregate_downsample(series, time_bin_size=6*u.hour, aggregate_func=np.nanstd)"
                )
                note = "Bin the prepared Kepler-69 flux series into six-hour intervals."
            else:
                name = "ZTF · Grouped scatter" if section == "callback" else "ZTF · Parquet to ECSV"
                detail = f"{label} · {detail}"
                m.update(scope="accelerate_tables", arguments="aggregate=True")
                m["call"] = "grouped.groups.aggregate(np.nanstd)"
                note = (
                    "Time only the reduction on already grouped ZTF magnitude measurements."
                    if section == "callback"
                    else "Read the ZTF data, filter, group, measure variability and write ECSV."
                )
            control = "Original / repeat {:.3f}× [{:.3f}, {:.3f}].".format(*m["control"])
            yield item(name, detail, m, f"<p>{note} {control}</p>", 321, method=section != "total")

    for task in (*RANGE_CALLS, "total"):
        for sources, visits, m in range_rows(task):
            name = "ZTF range · " + RANGE_CALLS.get(task, "Parquet to ECSV")
            if task == "total":
                note = (
                    "Read and filter visits, group, measure both extrema with np.nanmin and "
                    "np.nanmax and write sources with a range of at least 0.5 mag to ECSV."
                )
            else:
                end = "brightest" if task == "minimum" else "faintest"
                note = f"Find the {end} visit per source on a grouped table. Skip missing values."
            lo, hi = m["repeat_interval"]
            control = f"Astropy / repeat {m['control']:.3f}× [{lo:.3f}, {hi:.3f}]."
            yield item(
                name,
                f"{sources} · {visits}",
                m,
                f"<p>{note} {control}</p>",
                329,
                method=task != "total",
            )


def position_rows():
    def details(note, m):
        low, high = m["repeat_interval"]
        return (
            f"<p>{note} {m['rounds']} rounds. Stock / repeat "
            f"{m['control']:.3f}× [{low:.3f}, {high:.3f}].</p>"
        )

    for stage in STAGES:
        for label, detail, m in position_measurements(stage):
            method = stage == "constructor"
            name = CALL if method else "ZTF · File to file"
            note = (
                "Parse ZTF decimal coordinates from a list of strings already in memory."
                if method
                else "Read the ZTF target list, build SkyCoord, transform to Galactic coordinates "
                "and write the result. Reading numeric columns with NumPy and using "
                f"stock Astropy took {m['numeric']:,.3f} ms for the same job."
            )
            note += f" The previous Rastropy build took {m['previous']:,.3f} ms."
            if m["stable"]:
                ratio, lo, hi = m["change"]
                note += f" Previous / current {ratio:.3f}× [{lo:.3f}, {hi:.3f}]."
            yield item(name, f"{label} · {detail}", m, details(note, m), 324, method=method)
    name, detail, m = sdss_row()
    note = (
        f"Run {escape(m['call'])} on SDSS DR7 quasar names in memory and select "
        "73,277 at |b| ≥ 45°. Includes the Galactic transformation and scope entry and exit. "
        f"Extracting digits at fixed offsets with NumPy took {m['numeric']:,.3f} ms "
        "for the same selection. That approach requires this exact name format."
    )
    yield item(name, detail, m, details(note, m), 324)


def detector_arithmetic():
    notes = {
        "calibrate": "Subtract the measured sky model, then convert ADU to electrons in one scope.",
        "multiply": "Multiply a CCDData exposure by a gain of 1.1 electrons per ADU.",
        "subtract": "Subtract the fixed background estimated from the column medians.",
        "copy": "Copy the pixels and standard deviations. This path uses Python and NumPy.",
        "reduction": "All 31 statements. All scoped runs also use accelerate_ccdproc().",
    }
    for case in OPERATIONS:
        for label, detail, m in arithmetic_rows(case):
            info = (
                f"<p>{notes[case]} With the option off, the same Rastropy build took "
                f"{m['previous']:,.3f} ms. Prior CCD mode took {m['baseline']:,.3f} ms. "
                f"Includes scope costs. {m['rounds']} paired rounds."
            )
            if m["stable"]:
                ratio, low, high = m["change"]
                info += f" Prior / current CCD mode {ratio:.3f}× [{low:.3f}, {high:.3f}]."
            yield item(label, detail, m, info + "</p>", 328, method=case != "reduction")


def ccd_rows():
    for label, detail, m in ccd_measurements("regions"):
        guide = label == "Full CCDProc guide"
        description = (
            "All Rastropy runs also use accelerate_uncertainties(ccd_arithmetic=True). "
            "The Projects tab uses the default detector on another host."
            if guide
            else "Rust detects and repairs cosmic rays in four passes. "
            "The exposure is in memory before timing."
        )
        info = (
            f"<p>{description} With fusion off, the same build took {m['previous']:,.3f} ms. "
            f"Earlier fused Rust took {m['baseline']:,.3f} ms. {m['rounds']} paired rounds."
        )
        if m["stable"]:
            ratio, lo, hi = m["change"]
            info += f" Default / fused {ratio:.3f}× [{lo:.3f}, {hi:.3f}]."
            if hi < 1:
                info += " The default was faster."
            ratio, lo, hi = m["revision"]
            info += f" Earlier / current fused {ratio:.3f}× [{lo:.3f}, {hi:.3f}]."
        yield item(label, detail, m, info + "</p>", 331, method=not guide)
    for case in ("clean", "filter7"):
        method = case == "clean"
        note = (
            "Clean the Palomar CCDData and return its cosmic-ray mask. Includes all four "
            "iterations and 17 Rust filters."
            if method
            else "One internal Astro-SCRAPPY filter on a prepared Palomar electron plane. "
            "The full cleaning call also detects cosmic rays, grows the mask and repairs pixels."
        )
        for label, detail, m in ccd_measurements(case):
            info = (
                f"<p>{note} Each measurement includes scope entry and exit. "
                f"With lacosmic=False the same build took {m['previous']:,.3f} ms. "
                f"{m['rounds']} paired rounds.</p>"
            )
            yield item(label, detail, m, info, 325, method=method)


def display_rows():
    """Show one whole operation and two separate clocks for each input size."""

    def case(row, scope, call):
        mid, lo, hi = row["stock"]
        stable = row["decision"] != "Unstable"
        m = dict(
            stock=1000 * row["times"]["stock"],
            scoped=1000 * row["times"]["current"],
            ratio=mid if stable else None,
            low=lo,
            high=hi,
            stable=stable,
            scope=scope,
            call=call,
        )
        if row["decision"] == "Inconclusive":
            m["note"] = "No clear gain"
        return m

    sizes = ("1,025,430", "2,075,543", "3,961,800")
    for count, pixels, row in zip((2, 4, 8), sizes, mosaic_colors.results().values(), strict=True):
        stable = row["decisions"][0] != "Unstable repeat"
        mid, lo, hi = row["ratios"][1]
        times = row["seconds"]
        m = dict(
            stock=times["stock"] * 1e3,
            scoped=times["current"] * 1e3,
            stable=stable,
            ratio=mid if stable else None,
            low=lo,
            high=hi,
            scope="accelerate_image_rendering",
            arguments="fused=True",
            call="colorizer.to_rgba(image)",
        )
        if row["decisions"][0] == "Inconclusive":
            m["note"] = "No clear gain"
        info = (
            "<p>Stock uses Matplotlib with Normalize(600, 800) and a ready viridis palette. "
            "Rastropy scales the image and looks up each color in one Rust loop. "
            f"Palette lookup alone in Rust took {times['previous'] * 1e3:.3f} ms. "
            "Includes scope setup and exit. The 24 paired rounds exclude mosaicking and export.</p>"
        )
        yield item(
            "Matplotlib Colorizer.to_rgba",
            f"M17 · {count} tiles · {pixels} pixels",
            m,
            info,
            356,
            method=True,
        )

    fields = rendering.study()
    labels = {
        "wall": (
            "FITS to RGBA",
            None,
            "Read FITS, select 99% limits and keep full color planes. Excludes PNG encoding.",
        ),
        "normalize": (
            "ImageNormalize",
            "norm(image)",
            'Use norm = simple_norm(image, "sqrt", percent=99, clip=True). Time only norm(image).',
        ),
        "color": (
            "Matplotlib Colormap",
            "cmap(intensity, bytes=True)",
            "Map those normalized pixels to viridis RGBA bytes.",
        ),
    }
    for k, (name, call, note) in labels.items():
        for task in ("medium", "large", "super"):
            v = fields[task][k]
            m = case(v, "accelerate_image_rendering", call)
            if k == "wall":
                m.update(second_scope="accelerate_fits", third_scope="accelerate_image_limits")
            info = (
                f"<p>{note} Prior Rastropy with FITS and percentile acceleration took "
                f"{1000 * v['times']['previous']:,.3f} ms. {rendering.CASES[task]} matched rounds. "
                f"Stock / repeat {rendering.fmt(v['control'])}.</p>"
            )
            yield item(
                name, "Palomar · " + rendering.description(task), m, info, 354, method=bool(call)
            )
    _, fields = legends.results()
    labels = {
        "job": (
            "Sky map to PNG",
            None,
            "Read the catalog, create SkyCoord and WCSAxes, plot points and encode an image.",
        ),
        "legend": (
            "Legend placement",
            "legend.get_window_extent(renderer)",
            "Place a legend on a prepared WCSAxes figure. Includes scope entry and exit.",
        ),
        "count": (
            "Ten point counts",
            "[box.count_contains(xy) for box in boxes]",
            "Test ten rectangles on display coordinates inside an open scope.",
        ),
    }
    for k, (name, call, note) in labels.items():
        for task, n in legends.SIZES.items():
            v = fields[task][k]
            m = case(v, "accelerate_plot_legends", call)
            info = f"<p>{note} 12 matched rounds. Stock / repeat {legends.fmt(v['control'])}.</p>"
            yield item(name, f"ZTF DR24 · {n:,} positions", m, info, 353, method=bool(call))


def panel(key, heading, hint, rows):
    footer = "Shorter is faster. Compare bars within a row. Ranges are 95% bootstrap intervals."
    if key == "projects":
        footer += " One of ten selected projects cleared 100×. Usage frequencies are unknown."
    items = "\n".join(rows)
    return f"""<div id="{key}">
<p class="hint">{hint}</p>
<div class="cols"><span>{heading}</span><span>Median elapsed time</span>
<span data-saved="Time saved">Speedup</span></div>
{items}
<footer>{footer}</footer>
</div>"""


def render():
    pixel_groups = pixel_charts.data()
    angle_groups = angle_charts.data()
    stack_groups = stack_charts.data()
    earth_groups = earth_charts.data()
    ft2_groups = ft2_charts.data()
    motion_groups = motion_charts.data()
    cosmology_groups = cosmology_charts.data()
    record_groups = record_charts.data()
    keyword_groups = keyword_stats.data()
    metadata_groups = metadata_stats.data()
    summary_groups = summary_stats.data()
    image_groups = image_stats.data()
    open_groups = open_stats.data()
    zscale_groups = zscale_stats.data()
    unsigned_groups = unsigned_stats.data()
    mask_groups = mask_stats.data()
    panels = [
        panel(
            "common",
            "Original Astropy call",
            "11 frequent names on one CPU. The last row shows a different input for Quantity. "
            "Open a row for the matching code and what changed.",
            common_rows(),
        ),
        panel(
            "methods",
            "Original method or function",
            "Open a row to see the original call and all active Rastropy scopes.",
            [
                *astropy_rows(True),
                *stack_rows(stack_groups, True),
                *earth_rows(earth_groups, True),
                *ft2_rows(ft2_groups, True),
                *motion_rows(motion_groups, True),
                *distance_rows(cosmology_groups, True),
                *record_rows(record_groups, True),
                *mask_rows(mask_groups, "read"),
                *keyword_rows(keyword_groups, True),
                *metadata_rows(metadata_groups, True),
                *summary_rows(summary_groups, True),
                *fits_open_rows(open_groups, True),
                *zscale_rows(zscale_groups, True),
                *unsigned_rows(unsigned_groups, True),
                *fits_image_rows(image_groups, True),
                *angle_rows(angle_groups, True),
                *jackknife_rows(True),
                *pixel_rows(pixel_groups, True),
                *wcs_rows(),
                *map_rows(),
                *minuit_rows(),
                *iteration_rows("iteration"),
                *quantity_rows("collect"),
            ],
        ),
        panel(
            "files",
            "File-based job",
            "These jobs include local file input and output. Open a row for the measured steps.",
            [
                *astropy_rows(False),
                *stack_rows(stack_groups, False),
                *earth_rows(earth_groups, False),
                *ft2_rows(ft2_groups, False),
                *motion_rows(motion_groups, False),
                *distance_rows(cosmology_groups, False),
                *record_rows(record_groups, False),
                *mask_rows(mask_groups, "map"),
                *keyword_rows(keyword_groups, False),
                *metadata_rows(metadata_groups, False),
                *summary_rows(summary_groups, False),
                *fits_open_rows(open_groups, False),
                *zscale_rows(zscale_groups, False),
                *unsigned_rows(unsigned_groups, False),
                *fits_image_rows(image_groups, False),
                *angle_rows(angle_groups, False),
                *jackknife_rows(False),
                *pixel_rows(pixel_groups, False),
                *script_rows(),
                *iteration_rows("total"),
                *quantity_rows("total"),
            ],
        ),
        panel(
            "projects",
            "Astronomy project",
            "Original uses the unmodified packages. Rastropy can accelerate Astropy or its caller.",
            project_rows(),
        ),
        panel(
            "fits",
            "FITS metadata and I/O",
            "Open a row for code or timing details. The scope shown is the added operation. "
            "The red bar includes all active scopes.",
            fits_rows(),
        ),
        panel(
            "catalogs",
            "SDSS DR7 tables",
            "Compare index construction, Table.loc and full FITS jobs in two input orders. "
            "Earlier studies compare names and IDs, byte order, gathering and search.",
            catalog_rows(),
        ),
        panel(
            "bootstrap",
            "SDSS bootstrap",
            "Compare each pair within its row. Open a row for vectorized NumPy and repeat times.",
            bootstrap_rows(),
        ),
        panel(
            "scatter",
            "Light curves",
            "Compare transits, scatter, binning and brightness ranges. File jobs include I/O.",
            [*transit_rows(), *scatter_rows()],
        ),
        panel(
            "positions",
            "Sky positions",
            "The first three rows time SkyCoord on ZTF lists. The next three include file I/O "
            "and a Galactic transform. The SDSS selection starts with names in memory.",
            position_rows(),
        ),
        panel(
            "solar",
            "Solar coordinates",
            "Each SDO/AIA grid shows four calls together. Each method lists the backend "
            "inside the scope. Open a row for code and the stock repeat check.",
            solar_rows(),
        ),
        panel(
            "arithmetic",
            "CCDData arithmetic",
            "All three image sizes come from one Palomar exposure. The guide uses a "
            "small example. Open a row for the original and accelerated calls.",
            detector_arithmetic(),
        ),
        panel(
            "ccd",
            "CCDProc and Astro-SCRAPPY",
            "The first four rows use fusion. Expand for default and prior Rust times on the "
            "same host. The remaining rows come from an earlier study of median filters.",
            ccd_rows(),
        ),
        panel(
            "display",
            "Image display",
            "M17 maps pixels to colors. Palomar loads FITS images. ZTF plots a sky catalog. "
            "The smaller operations explain individual costs and overlap with the full jobs.",
            display_rows(),
        ),
    ]
    return TEMPLATE.read_text().replace("<!-- comparisons -->", "\n".join(panels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for path, data in (
        (OUTPUT, render()),
        (OUTPUT.with_name("quick-compare.html"), quick_compare()),
        (OUTPUT.parent / "benchmarks/development329/compare.html", range_compare()),
        (solar.HERE / "compare.html", solar_compare()),
        (catalogs.HERE / "compare.html", catalog_compare()),
        (names.HERE / "compare.html", name_compare()),
    ):
        if check:
            if path.read_bytes() != data.encode():
                raise SystemExit(
                    f"Stale {path.name}. Run uv run --locked python -m scripts.compare_benchmarks"
                )
        else:
            path.write_bytes(data.encode())


if __name__ == "__main__":
    main()
