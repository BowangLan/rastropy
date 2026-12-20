"""Inspect the original ten archives and notebook blobs without executing their code."""

import ast
import hashlib
import json
import sys
import tarfile
import warnings
from collections import Counter
from pathlib import Path

from checks.public_api.survey import ranking
from docs.benchmarks.development229.packages import INDEX, included, reader, sha
from docs.benchmarks.development368.collect import git, require
from docs.benchmarks.development368.survey import notebooks
from docs.benchmarks.development378.forms import calls

HERE = Path(__file__).resolve().parent
TARGET = "astropy.units.Quantity"


def archives(folder):
    for project, ref in json.loads(INDEX.read_bytes()).items():
        filename = folder / ref["filename"]
        require(
            filename.stat().st_size == ref["size"] and sha(filename.read_bytes()) == ref["sha256"],
            project,
        )
        with tarfile.open(filename, mode="r:gz") as archive:
            for member in archive:
                path = member.name.partition("/")[2]
                if not (member.isfile() and included(path, project)):
                    continue
                raw = archive.extractfile(member).read()
                sites = [
                    (s["line"], s["column"]) for fn, s in reader.calls(raw, path) if fn == TARGET
                ]
                if not sites:
                    continue
                nodes = {
                    (n.lineno, n.col_offset): n
                    for n in ast.walk(ast.parse(raw))
                    if isinstance(n, ast.Call)
                }
                for key in sites:
                    yield project, path, nodes[key]


def tutorials(folder):
    for row in notebooks():
        expected = row["calls"].get(TARGET, 0)
        if not expected:
            continue
        repo = folder / (row["repo"].replace("/", "_") + ".git")
        raw = git(repo, "cat-file", "blob", row["blob"])
        require(
            hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == row["blob"], "notebook hash"
        )
        found = list(calls(json.loads(raw), (TARGET,)))
        require(len(found) == expected, row["path"])
        for _, node in found:
            yield row["repo"], row["path"], node


def kind(node):
    if isinstance(node, ast.Constant):
        return type(node.value).__name__
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, (ast.UAdd, ast.USub))
        and isinstance(node.operand, ast.Constant)
    ):
        return type(node.operand.value).__name__
    return type(node).__name__


def shape(node):
    keys = tuple(sorted(kw.arg or "**" for kw in node.keywords))
    if any(isinstance(a, ast.Starred) for a in node.args):
        return "*"
    if len(node.args) == 2 and not keys:
        return "pair"
    if len(node.args) == 1 and keys == ("unit",):
        return "keyword"
    if len(node.args) == 1 and not keys:
        return "single"
    return "other"


def describe(project, path, node):
    form = shape(node)
    key = [project, path, node.lineno, node.col_offset, form]
    if form not in ("pair", "keyword", "single"):
        return key + [None, None, None]
    value = node.args[0]
    label = kind(value)
    number = ast.literal_eval(value) if label in ("float", "int") else None
    unit = node.args[1] if form == "pair" else node.keywords[0].value if form == "keyword" else None
    if unit is None:
        name = "implicit"
    elif isinstance(unit, ast.Constant) and type(unit.value) is str:
        name = "text:" + unit.value
    elif (
        isinstance(unit, ast.Attribute)
        and isinstance(unit.value, ast.Name)
        and unit.value.id == "u"
    ):
        name = "u." + unit.attr
    else:
        name = "dynamic"
    return key + [label, number, name]


def validate(items):
    books = [row for row in notebooks() if row["calls"].get(TARGET)]
    row = next(t for t in ranking() if t["target"] == TARGET)
    require(len(books) == 6 and row["sites"] == 498, "corpus")
    require(set(items) == {"notebooks", "packages"}, "populations")
    require(
        Counter((v[0], v[1]) for v in items["notebooks"])
        == Counter({(r["repo"], r["path"]): r["calls"][TARGET] for r in books}),
        "notebook hits",
    )
    require(
        Counter(tuple(v[:4]) for v in items["packages"])
        == Counter((r["project"], r["file"], r["line"], r["column"]) for r in row["references"]),
        "package sites",
    )
    for source, total, pairs, single, named, integers, floats in (
        ("notebooks", 8, 5, 2, 1, 1, 3),
        ("packages", 498, 225, 155, 55, 9, 26),
    ):
        sites = items[source]
        forms = Counter(r[4] for r in sites)
        require(sites == sorted(sites) and len(sites) == total, "count")
        require(
            [forms[k] for k in ("pair", "single", "keyword")] == [pairs, single, named], "forms"
        )
        require(
            sum(type(r[6]) is int for r in sites) == integers
            and sum(type(r[6]) is float for r in sites) == floats,
            "constants",
        )
    return items


def survey(notebook_dir, package_dir):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return validate(
            {
                "notebooks": sorted(describe(*record) for record in tutorials(notebook_dir)),
                "packages": sorted(describe(*record) for record in archives(package_dir)),
            }
        )


def encode(items):
    return (
        "{\n"
        + ",\n".join(
            f'  "{name}": [\n' + ",\n".join("    " + json.dumps(row) for row in rows) + "\n  ]"
            for name, rows in items.items()
        )
        + "\n}\n"
    )


if __name__ == "__main__":
    print(encode(survey(*map(Path, sys.argv[1:]))), end="")
