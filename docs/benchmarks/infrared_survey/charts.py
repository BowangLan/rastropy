"""Publish or audit all infrared comparison artifacts from the original draws."""

import argparse
import json

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_survey import (
    analysis,
    graphic,
    lights,
    photometry,
    report,
    sensitivity,
    verify,
)
from docs.benchmarks.infrared_survey.archive import HERE


def verify_power(doc, power, baseline):
    require(power["revision"] == "31650e46d0620d65989aab83d17cf7dc39976e94", "probe code")
    require(power["runner"] == "50692185337" and power["python"] == "3.12.16", "probe host")
    require(power["script"] == sha(HERE / "photometry.py"), "diagnostic changed")
    require(power["disabled"] == photometry.DISABLED, "probe features")
    require(power["default"]["power"]["current"] == "X86_V4", "vector conversion")
    require(power["restricted"]["power"]["current"] == "baseline(X86_V2)", "baseline conversion")
    require(power["default"]["visits"] == doc["inputs"]["visits"], "default input")
    require(power["restricted"]["visits"] == baseline["inputs"]["visits"], "portable input")
    require(power["default"]["keys"] == power["restricted"]["keys"], "power keys")
    require(power["effects"]["exposure_flux"]["max_ulp"] == 1, "exposure rounding")
    return verify.compare(baseline, doc)


def artifacts(doc, measured):
    s, m = analysis.speed(doc), analysis.metrics(doc)
    require(m["observed"]["matched"] == 225 and m["observed"]["candidates"] == 238, "summary")
    require(
        all(v["decision"] == "Faster" for q in s["stats"].values() for v in q.values()), "controls"
    )
    curves = lights.prepare(doc, measured)
    page = (HERE / "explorer.html").read_text()
    require(page.count("__DATA__") == 1, "HTML marker")
    payload = canonical(dict(stats=s, science=m, rows=lights.display(curves))).decode()
    outputs = {
        "recovery.csv": analysis.host_csv(doc),
        "times.csv": analysis.timings_csv(doc),
        "visits.csv": lights.samples_csv(curves),
        "compare.html": page.replace("__DATA__", payload.replace("<", r"\u003c")),
        "REPORT.md": report.build(doc, s, m),
    }
    for suffix, mobile in (("", False), ("-mobile", True)):
        outputs[f"speed{suffix}.svg"] = graphic.timings(s, m, mobile=mobile)
        outputs[f"recovery{suffix}.svg"] = graphic.recovery(m, mobile=mobile)
    return outputs


def generate(*, git=False, check=False):
    doc, power, baseline = sensitivity.load()
    require(doc == verify.read(with_git=git), "study file")
    delta = verify_power(doc, power, baseline)
    controls = verify.portability(doc, baseline)
    measured = verify.scalar(doc, photometry.measured_table(power, doc), detailed=True)
    for name, contents in artifacts(doc, measured).items():
        path = HERE / name
        if check:
            require(path.read_bytes() == contents.encode(), f"stale {name}")
        else:
            path.write_bytes(contents.encode())
    return dict(
        chronological=doc["scores"]["observed"],
        cross_processor=delta,
        conversion_sensitivity=controls,
        scalar_comparison=measured[-1],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true", help="require original figures and CSVs")
    p.add_argument("--git", action="store_true", help="read the measured Git tree")
    args = p.parse_args()
    print(json.dumps(generate(git=args.git, check=args.check), indent=2))
