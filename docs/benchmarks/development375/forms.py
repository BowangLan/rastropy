"""Count the actual argument spellings at the selected ZScaleInterval sites."""

import ast
import json
import sys
from collections import Counter
from pathlib import Path

from docs.benchmarks.development368.collect import git, require
from docs.benchmarks.development368.scan import bindings, inspect_source, parse_cell
from docs.benchmarks.development368.survey import notebooks

API = "astropy.visualization.ZScaleInterval"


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

        def literal(item):
            return repr(item.value) if isinstance(item, ast.Constant) else "expression"

        arguments = [literal(arg) for arg in node.args] + [
            f"{kw.arg}={literal(kw.value)}" for kw in node.keywords
        ]
        yield "ZScaleInterval(" + ", ".join(arguments) + ")"


def report(root):
    forms = Counter()
    repos = Counter()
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
        repos[row["repo"]] += 1
        forms.update(observations)
    require(sources == 16 and sum(forms.values()) == 19, "survey totals")
    return dict(notebooks=sources, sites=sum(forms.values()), forms=forms, repositories=repos)


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
