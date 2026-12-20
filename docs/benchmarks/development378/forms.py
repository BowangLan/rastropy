"""Describe the argument forms of frequently seen Astropy APIs, without executing notebooks."""

import ast
import json
import sys
import warnings
from collections import Counter
from pathlib import Path

from docs.benchmarks.development368.collect import git, require
from docs.benchmarks.development368.scan import bindings, inspect_source, parse_cell
from docs.benchmarks.development368.survey import notebooks, summary


def calls(doc, names):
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
        full = ".".join((prefix, *reversed(chain)))
        if line < node.lineno and full in names:
            yield full, node


def form(node):
    require(not any(isinstance(a, ast.Starred) for a in node.args), "starred")
    return (
        str(len(node.args))
        + " positional"
        + "".join(" + " + k for k in sorted(kw.arg or "**" for kw in node.keywords))
    )


def report(root):
    names = [k for k, v in summary().items() if v["notebooks"] >= 25 or v["libraries"] >= 7]
    shapes = {k: Counter() for k in names}
    inputs = {k: Counter() for k in names}
    first = {k: {} for k in names}
    sources = {}
    for row in notebooks():
        counts = {k: row["calls"][k] for k in names if k in row["calls"]}
        if not counts:
            continue
        folder = root / (row["repo"].replace("/", "_") + ".git")
        doc = json.loads(git(folder, "cat-file", "blob", row["blob"]))
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=SyntaxWarning)
            extracted = inspect_source(doc)
            require(all(row[k] == v for k, v in extracted.items()), "source identity")
            found = list(calls(doc, names))
        require(Counter(k for k, _ in found) == counts, "call totals")
        sources[row["blob"]] = {k: Counter() for k in counts}
        for k, node in found:
            shape = form(node)
            shapes[k][shape] += 1
            sources[row["blob"]][k][shape] += 1
            first[k].setdefault(shape, dict(repo=row["repo"], path=row["path"], blob=row["blob"]))
            arg = node.args[0] if node.args else None
            inputs[k][type(arg).__name__] += 1
    require(
        len(sources) == 184 and sum(sum(v.values()) for v in shapes.values()) == 1421,
        "all frequent sites",
    )
    return dict(
        methods={k: dict(forms=shapes[k], arg0=inputs[k], examples=first[k]) for k in names},
        sources=sources,
    )


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
