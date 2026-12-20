"""Count the actual argument spellings at the selected fits.open sites."""

import ast
import json
import sys
from collections import Counter
from pathlib import Path

from docs.benchmarks.development368.collect import git, require
from docs.benchmarks.development368.scan import bindings, inspect_source, parse_cell
from docs.benchmarks.development368.survey import notebooks

API = "astropy.io.fits.open"


def calls(doc):
    tree = ast.Module(body=[], type_ignores=[])
    offset = 0
    for cell in doc["cells"]:
        if cell["cell_type"] != "code":
            continue
        text = "".join(cell["source"]).replace("\r\n", "\n").strip("\n")
        if not text.strip():
            continue
        body, _ = parse_cell(text)
        tree.body.extend(ast.increment_lineno(node, offset) for node in body)
        offset += text.count("\n") + 2
    roots = bindings(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        expr = node.func
        chain = []
        while isinstance(expr, ast.Attribute):
            chain.append(expr.attr)
            expr = expr.value
        if not isinstance(expr, ast.Name) or expr.id not in roots:
            continue
        prefix, line = roots[expr.id]
        if line >= node.lineno or ".".join((prefix, *reversed(chain))) != API:
            continue
        count = len(node.args)
        opts = sorted(kw.arg or "**" for kw in node.keywords)
        mode = next((kw.value for kw in node.keywords if kw.arg == "mode"), None)
        require(not any(isinstance(a, ast.Starred) for a in node.args), "starred")
        require(mode is None or isinstance(mode, ast.Constant), "dynamic mode")
        yield str(count) + " positional" + "".join(" + " + k for k in opts), mode and mode.value


def report(root):
    forms = Counter()
    modes = Counter()
    sources = 0
    for row in notebooks():
        total = row["calls"].get(API, 0)
        if not total:
            continue
        folder = root / (row["repo"].replace("/", "_") + ".git")
        doc = json.loads(git(folder, "cat-file", "blob", row["blob"]))
        extract = inspect_source(doc)
        require(all(row[k] == v for k, v in extract.items()), "source identity")
        observations = list(calls(doc))
        require(len(observations) == total, "sites")
        sources += 1
        for key, mode in observations:
            forms[key] += 1
            if mode is not None:
                modes[mode] += 1
    require(sources == 106 and sum(forms.values()) == 386, "survey totals")
    return dict(
        notebooks=sources, sites=sum(forms.values()), forms=forms, explicit_mode_keyword=modes
    )


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
