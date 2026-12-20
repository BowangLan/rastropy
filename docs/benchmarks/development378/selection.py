"""Check the survey against the ASTs of the functions used in the measured workload."""

import ast

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.development378.forms import form
from docs.benchmarks.development378.tasks import CASES, PRIMARY
from docs.benchmarks.development378.usage import usage


def example_sites(tree):
    """Resolve only the simple, top-level imports used in the measured module."""
    imports = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            require(
                node in tree.body
                and isinstance(node, ast.ImportFrom)
                and not node.level
                and (node.module or "").split(".")[0] == "astropy",
                "top-level Astropy imports",
            )
            for alias in node.names:
                name = alias.asname or alias.name
                require(name not in imports and name != "*", "unique imports")
                imports[name] = (node.module + "." + alias.name, node.lineno)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            require(node.id not in imports, "shadowed import")
        if isinstance(node, ast.arg):
            require(node.arg not in imports, "shadowed import")
        require(
            getattr(node, "name", None) not in imports or isinstance(node, ast.alias),
            "shadowed import",
        )
        if isinstance(node, ast.Call):
            name, _, attr = ast.unparse(node.func).partition(".")
            if name in imports:
                root, line = imports[name]
                require(line < node.lineno, "call before import")
                yield root + ("." + attr if attr else ""), node


def select(source):
    counts = usage()
    by_name = counts.pop("methods")
    require(
        counts
        == dict(
            names=11,
            any_name=184,
            all_names=88,
            name_sites=1421,
            any_form=147,
            all_forms=29,
            form_sites=890,
            library_sites=1140,
        ),
        "selection",
    )
    require([CASES[k].api for k in PRIMARY] == list(by_name), "rank order")
    require(CASES["collect"].api == CASES["scalar"].api, "extra case")
    tree = ast.parse(source)
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    require([f.name for f in functions] == [v.function for v in CASES.values()], "function order")
    sites = list(example_sites(tree))
    require(len(sites) == len(CASES), "measured API site count")
    result = {}
    for (tier, case), fn in zip(CASES.items(), functions, strict=True):
        inside = [(k, n) for k, n in sites if fn.lineno <= n.lineno <= fn.end_lineno]
        require(len(inside) == 1, fn.name)
        [(key, node)] = inside
        require(key == case.api and form(node) == by_name[key]["form"], fn.name + " signature")
        result[tier] = dict(
            line=node.lineno, expr=ast.get_source_segment(source, node), **by_name[key]
        )
    return result


def signatures():
    return select((ROOT / "examples/common_calls.py").read_text())


if __name__ == "__main__":
    for key, value in signatures().items():
        print(key, value["expr"], value["form"], value["hits"], "/", value["sites"])
