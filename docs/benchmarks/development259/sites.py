"""Find candidate index and stable sort calls without inferring receiver types."""

import ast
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find(root):
    results = {}
    for project, release in json.loads(
        (HERE.parent / "development229/releases.json").read_bytes()
    ).items():
        body = (root / release["filename"]).read_bytes()
        assert hashlib.sha256(body).hexdigest() == release["sha256"]
        matches = []
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
            for entry in tar:
                path = Path(entry.name)
                if (
                    not entry.isfile()
                    or path.suffix != ".py"
                    or project.replace("-", "_") not in path.parts[1:]
                ):
                    continue
                if {
                    "tests",
                    "examples",
                    "docs",
                    "benchmarks",
                    "extern",
                    "vendor",
                    "test",
                }.intersection(path.parts) or path.name.startswith("test_"):
                    continue
                source = tar.extractfile(entry).read()
                if not any(key in source for key in (b"sort", b"add_index")):
                    continue
                tree = ast.parse(source)
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                        continue
                    method = node.func.attr
                    if method == "add_index":
                        mode = "index"
                    elif method in {"sort", "argsort"}:
                        mode = None
                        for kw in node.keywords:
                            if not isinstance(kw.value, ast.Constant):
                                continue
                            value = kw.value.value
                            if kw.arg == "kind" and value in {"stable", "mergesort"}:
                                mode = value
                            if kw.arg == "stable" and value is True:
                                mode = "stable=True"
                        if mode is None:
                            continue
                    else:
                        continue
                    matches.append(
                        [str(path), node.lineno, method, mode, ast.unparse(node.func.value)[:80]]
                    )
        results[project] = sorted(matches)
    return results


if __name__ == "__main__":
    print(json.dumps(find(Path(sys.argv[1])), indent=2))
