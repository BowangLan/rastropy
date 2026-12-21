"""Offer every platform in the same offline chart as the installed demo."""

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import results
from docs.benchmarks.development275.schedule import require
from rastropy import _demo_report as render

OCCASIONS = {"build": "Wheel check", "public": "Fresh install", "first": "First schedule"}


def split(report):
    """Separate the varying evidence from the common light curve and page controls."""
    html = render.page(report).decode()
    top, rest = html.split('<section id="blocks">')
    panels, rest = rest.split("<section>")
    light_curve, rest = rest.split("</section>")
    text, script = rest.split("</main>")
    return (top, "<section>" + light_curve + "</section>", script), (
        '<section id="blocks">' + panels,
        text,
    )


def page(samples):
    require(len(samples) and set(samples) <= set(OCCASIONS), "measurements")
    initial = next(iter(samples))
    require(results.EXAMPLE in samples[initial], "initial measured example")
    common, (panels, text) = split(samples[initial][results.EXAMPLE])
    top, light, footer = common
    top = (
        top.replace("LOCAL TEST", "897 OBSERVATIONS")
        .replace("Local comparison", "Recorded installations")
        .replace("Both comparisons matched Astropy", "Both methods matched the local Astropy")
    )
    keys = {c.stem(v, h, p) for v in (7, 8) for h in c.base.HOSTS for p in c.base.PYTHONS}
    cards = []
    for occasion, builds in samples.items():
        require(set(builds) == keys, "18 installations")
        for key, report in builds.items():
            host = report["machine"]
            labels = [
                x
                for x, fields in c.base.HOSTS.items()
                if tuple(fields[1:3]) == (host["os"], host["architecture"])
            ]
            py = ".".join(host["python"].split(".")[:2])
            edition = 7 if host["astropy"] == c.base.REFERENCE[7] else 8
            require(
                len(labels) == 1
                and host["astropy"] == c.base.REFERENCE[edition]
                and key == c.stem(edition, labels[0], py),
                "menu and build",
            )
            require(report["format"] == (1 if occasion == "first" else 2), "timing schedule")
            shared, parts = split(report)
            require(shared == common, "shared figure and controls")
            name = f"{occasion}-{key}"
            cards.extend(
                [
                    f'<template id="{name}">{parts[0]}</template>',
                    f'<template id="{name}-notes">{parts[1]}</template>',
                ]
            )
    options = "".join(f'<option value="{k}">{OCCASIONS[k]}</option>' for k in samples)
    selector = (c.HERE / "selector.html").read_text()
    css, rest = selector.split("</style>")
    controls, script = rest.split("<script>")
    controls = (
        controls.lstrip()
        .replace("%%SESSIONS%%", options)
        .replace(
            "%%INITIAL%%", "Linux x86-64 · Astropy 7.2.4 · Python 3.12 · " + OCCASIONS[initial]
        )
    )
    top = top.replace("</head>", css + "</style></head>").replace("<aside>", controls + "<aside>")
    intro, rest = top.split("<aside>")
    _, tail = rest.split("</aside>")
    top = (
        intro + "<aside>Median time per call. Shorter is faster. Compare each pair on its own. "
        "Hardware may differ between runs.</aside>" + tail
    )
    return (
        top
        + '<div id="panels">'
        + panels
        + "</div>"
        + light
        + '<div id="reference">'
        + text
        + "</div></main>"
        + footer.replace("</body>", "\n".join(cards) + "\n<script>" + script + "\n</body>")
    ).encode()


def observations(run):
    return {key: doc for key, (_, doc) in c.read(run).items()}


def chart(public=None):
    samples = {"build": observations(c.BALANCED)}
    if public is not None:
        samples["public"] = public
    samples["first"] = observations(c.ORIGINAL)
    return page(samples)
