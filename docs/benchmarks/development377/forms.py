"""Count the actual argument spellings at the selected Table.read sites."""

import ast
import json
import sys
from collections import Counter
from pathlib import Path

from docs.benchmarks.development368.collect import git, require
from docs.benchmarks.development368.scan import bindings, inspect_source, parse_cell
from docs.benchmarks.development368.survey import notebooks

API = "astropy.table.Table.read"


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
        yield node


def info(root):
    for row in notebooks():
        total = row["calls"].get(API, 0)
        if total:
            folder = root / (row["repo"].replace("/", "_") + ".git")
            doc = json.loads(git(folder, "cat-file", "blob", row["blob"]))
            extract = inspect_source(doc)
            require(all(row[k] == v for k, v in extract.items()), "source identity")
            found = list(calls(doc))
            require(len(found) == total, "sites")
            for node in found:
                yield row, node


def suffix(node):
    """Only classify a constant path or a literal suffix at the end of an f-string."""
    if isinstance(node, ast.JoinedStr) and node.values:
        node = node.values[-1]
    if not isinstance(node, ast.Constant) or type(node.value) is not str:
        return "unknown"
    for end in (".fits.gz", ".fits", ".fit", ".fts", ".fz"):
        if node.value.lower().endswith(end):
            return end
    return "other literal"


def literal(node):
    if not isinstance(node, ast.Constant) or type(node.value) not in (str, int):
        return "dynamic"
    return "string" if isinstance(node.value, str) else "integer"


def report(root):
    forms, formats, selectors, paths = (Counter() for _ in range(4))
    files = set()
    fits_hint = set()
    templates = set()
    hints = 0
    for row, node in info(root):
        files.add(row["blob"])
        require(
            1 <= len(node.args) <= 2 and not any(isinstance(a, ast.Starred) for a in node.args),
            "positional arguments",
        )
        kw = {k.arg: k.value for k in node.keywords}
        require(None not in kw and len(kw) == len(node.keywords), "keywords")
        forms[str(len(node.args)) + " positional" + "".join(" + " + k for k in sorted(kw))] += 1
        fmt = kw.get("format")
        require(
            fmt is None or (isinstance(fmt, ast.Constant) and type(fmt.value) is str),
            "explicit format",
        )
        spelling = "unspecified" if fmt is None else fmt.value
        formats[spelling] += 1
        end = suffix(node.args[0])
        paths[end] += 1
        if "hdu" in kw:
            selectors["hdu= " + literal(kw["hdu"])] += 1
            require(len(node.args) == 1, "two selectors")
        elif len(node.args) == 2:
            selectors["second positional " + literal(node.args[1])] += 1
        else:
            selectors["none"] += 1
        # Count each site once. A positional argument alone does not identify a format.
        if "hdu" in kw or spelling == "fits" or end in (".fits", ".fit", ".fts", ".fits.gz"):
            hints += 1
            fits_hint.add(row["blob"])
            templates.add(row["repo"])
    require(len(files) == 62 and sum(forms.values()) == 162, "site totals")
    return dict(
        notebooks=len(files),
        sites=sum(forms.values()),
        forms=forms,
        formats=formats,
        selectors=selectors,
        input_suffix=paths,
        fits_indications=dict(
            sites=hints, notebooks=len(fits_hint), repositories=sorted(templates)
        ),
    )


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
