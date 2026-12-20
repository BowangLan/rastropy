"""Create a self-contained HTML chart with complete data and side-by-side code."""

import json
from html import escape
from pathlib import Path

from docs.benchmarks.development275.schedule import require

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "scripts/method_comparison.html"
PROJECT = "https://github.com/BowangLan/rastropy"


def pair(id_, label, a, b):
    return dict(id=id_, label=label, methods=[a, b])


def view(id_, label, clock, keys, intro):
    return dict(id=id_, label=label, clock=clock, keys=keys, intro=intro)


def portable(study, title, ordering, names, pairs, views, rows):
    require(len(set(v["id"] for v in views)) == len(views) > 0, "views")
    require(len(set(p["id"] for p in pairs)) == len(pairs) > 0, "pairs")
    require(set(t for v in views for t in v["keys"]) == set(rows), "chart coverage")
    for v in views:
        require(len(set(v["keys"])) == len(v["keys"]), "duplicated task")
        for key in v["keys"]:
            r = rows[key]
            require(r["key"] == key, "task")
            for p in pairs:
                clock = v["clock"]
                q = r["clocks"][clock]
                score = q["scores"]["-".join(p["methods"])]
                require(type(score["stable"]) is bool and score["paired"][0] > 0, "score")
                require(p["id"] in r["scopes"], "scope")
                for arm in p["methods"]:
                    require(r["examples"][clock][arm] and arm in names, "example")
                    require(min(q["times"][arm], q["times"][arm + "2"]) > 0, "time")
                    require(len(q["checks"][arm]) == 3, "interval")

    payload = dict(names=names, pairs=pairs, views=views, rows=rows)
    options = ""
    if len(pairs) > 1:
        options = (
            '<label>Pair <select id="pair">'
            + "".join(
                f'<option value="{escape(p["id"])}">{escape(p["label"])}</option>' for p in pairs
            )
            + "</select></label>"
        )
    tabs = "\n".join(
        f'<button data-view="{escape(v["id"])}">{escape(v["label"])}</button>' for v in views
    )
    html = TEMPLATE.read_text()
    for name, val in (
        ("TITLE", escape(title)),
        ("INTRO", escape(views[0]["intro"])),
        ("PAIR", options),
        ("RANK", escape(ordering)),
        ("TABS", tabs),
        ("URL", f"{PROJECT}/blob/main/docs/benchmarks/development{study}"),
        (
            "DATA",
            json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False).replace(
                "<", r"\u003c"
            ),
        ),
    ):
        require(f"@@{name}@@" in html, "template marker")
        html = html.replace(f"@@{name}@@", val)
    require("@@" not in html, "incomplete chart")
    return html


def generate(entries, check):
    for path, content in entries:
        if check:
            require(path.read_text() == content, f"stale {path}")
        else:
            path.write_text(content)
