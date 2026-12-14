"""Count calls whose dotted spelling starts at a unique Astropy import."""

import ast
import hashlib
import json
import tarfile
from collections import defaultdict
from pathlib import Path

from benchmarks import downstream_imports as imports

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[1] / "workflow-evidence"


def bindings(tree):
    """Conservatively discard a name rebound anywhere in a file, including inner scopes."""
    roots = {}
    conflicts = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    return {}
                if isinstance(node, ast.ImportFrom):
                    label = alias.asname or alias.name
                    value = "." * node.level + (node.module or "") + "." + alias.name
                else:
                    label = alias.asname or alias.name.split(".")[0]
                    value = alias.name if alias.asname else label
                if node not in tree.body or value.split(".")[0] != "astropy":
                    conflicts.add(label)
                elif label in roots and roots[label][0] != value:
                    conflicts.add(label)
                else:
                    roots.setdefault(label, (value, node.lineno))
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            conflicts.add(node.id)
        elif isinstance(
            node,
            (
                ast.ClassDef,
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ExceptHandler,
                ast.MatchStar,
                ast.MatchAs,
                ast.TypeVar,
                ast.ParamSpec,
                ast.TypeVarTuple,
            ),
        ):
            conflicts.add(node.name)
        elif isinstance(node, ast.MatchMapping):
            conflicts.add(node.rest)
        elif isinstance(node, ast.arg):
            conflicts.add(node.arg)
    return {k: v for k, v in roots.items() if k not in conflicts}


def calls(source, path):
    tree = ast.parse(source, filename=path)
    roots = bindings(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        chain = []
        expr = node.func
        while isinstance(expr, ast.Attribute):
            chain.append(expr.attr)
            expr = expr.value
        if not isinstance(expr, ast.Name) or expr.id not in roots:
            continue
        prefix, line = roots[expr.id]
        if line < node.lineno:
            yield (
                ".".join([prefix, *reversed(chain)]),
                {
                    "file": path,
                    "line": node.lineno,
                    "column": node.col_offset,
                    "alias": expr.id,
                    "import_line": line,
                },
            )


def build():
    projects, files, _ = imports.inventory(EVIDENCE)
    sites = defaultdict(list)
    seen = set()
    for group in json.loads((EVIDENCE / "source-index.json").read_bytes())["artifacts"]:
        with tarfile.open(EVIDENCE / group["archive"]) as archive:
            for path in sorted(files.keys() & group["files"].keys()):
                meta = files[path]
                raw = imports.checked(archive.extractfile(path).read(), meta["sha256"], path)
                if "parsed_through_line" in meta:
                    raw = b"".join(raw.splitlines(keepends=True)[: meta["parsed_through_line"]])
                assert path not in seen
                seen.add(path)
                for target, site in calls(raw, path):
                    sites[target].append(dict(project=meta["project"], **site))
    assert seen == set(files) and len(files) == 49 and len(projects) == 10
    ranking = []
    for target, hits in sites.items():
        owners = sorted({hit["project"] for hit in hits})
        ranking.append(
            dict(
                target=target, projects=owners, count=len(owners), sites=len(hits), references=hits
            )
        )
    ranking.sort(key=lambda row: (-row["count"], -row["sites"], row["target"]))
    return dict(
        profile=imports.PROFILE,
        source_index=imports.INDEX,
        files=files,
        driver=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        targets=len(ranking),
        sites=sum(r["sites"] for r in ranking),
        ranking=ranking,
    )


if __name__ == "__main__":
    assert __debug__
    data = build()
    p = HERE / "direct_calls.json"
    raw = json.dumps(data, indent=2) + "\n"
    if p.exists():
        assert p.read_text() == raw
    else:
        p.write_text(raw)
    print(data["targets"], "targets,", data["sites"], "direct calls")
    for row in data["ranking"]:
        if row["count"] >= 2:
            print(row["count"], row["sites"], row["target"])
