"""Static direct-call counts in notebook file order. Never import a notebook."""

import ast
import hashlib
from collections import Counter

from docs.benchmarks.development218.direct_calls import bindings
from docs.benchmarks.development368.collect import encoded, require


def parse_cell(source):
    """Remove only standalone IPython lines reported as syntax errors by the parser."""
    lines = source.splitlines(keepends=True)
    if source.lstrip().startswith("%%"):
        return [], "magic"
    changed = False
    while True:
        try:
            parsed = ast.parse("".join(lines))
        except SyntaxError as exc:
            if not exc.lineno or exc.lineno > len(lines):
                return [], "unparsed"
            line = lines[exc.lineno - 1]
            # Top-level only. Never search/replace inside valid Python strings or expressions.
            if (
                not line.startswith(("%", "!"))
                or line.startswith("%%")
                or line.rstrip().endswith("\\")
            ):
                return [], "unparsed"
            lines[exc.lineno - 1] = "\n"
            changed = True
        else:
            return parsed.body, "filtered" if changed else "plain"


def hits(tree):
    roots = bindings(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        expr = node.func
        chain = []
        while isinstance(expr, ast.Attribute):
            chain.append(expr.attr)
            expr = expr.value
        if isinstance(expr, ast.Name) and expr.id in roots:
            target, line = roots[expr.id]
            if line < node.lineno:
                yield ".".join([target, *reversed(chain)])


def inspect_source(doc):
    language = doc["metadata"].get("language_info", {}).get("name")
    require(doc["nbformat"] == 4, "unexpected notebook format")
    if language != "python":
        return dict(exclude="other language")
    sources = []
    for cell in doc["cells"]:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"]).replace("\r\n", "\n").strip("\n")
            if source.strip():
                sources.append(source)
    if not sources:
        return dict(exclude="no source")
    review = {}
    tree = ast.Module(body=[], type_ignores=[])
    offset = 0
    for i, source in enumerate(sources, 1):
        body, mode = parse_cell(source)
        if mode != "plain":
            review[str(i)] = mode
        tree.body.extend(ast.increment_lineno(node, offset) for node in body)
        offset += source.count("\n") + 2
    wildcard = imports = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            wildcard |= any(alias.name == "*" for alias in node.names)
            imports |= not node.level and (node.module or "").split(".")[0] == "astropy"
        if isinstance(node, ast.Import):
            imports |= any(alias.name.split(".")[0] == "astropy" for alias in node.names)
    return dict(
        code=hashlib.sha256(encoded(sources)).hexdigest(),
        cells=len(sources),
        review=review,
        wildcard=wildcard,
        imports=imports,
        calls=dict(Counter(hits(tree))),
    )
