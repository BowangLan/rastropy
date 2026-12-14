"""Find candidate table indices in pinned public projects. No receiver-type inference."""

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
                if not any(key in source for key in (b"loc", b"add_index", b"with_index")):
                    continue
                tree = ast.parse(source)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Attribute) and node.attr in (
                        "add_index",
                        "loc_indices",
                        "loc",
                        "with_index",
                    ):
                        if isinstance(node.value, ast.Name) and node.value.id in (
                            "pd",
                            "datetime",
                            "dt",
                            "pandas",
                            "np",
                        ):
                            continue
                        matches.append(
                            [str(path), node.lineno, node.attr, ast.unparse(node.value)[:100]]
                        )
        results[project] = sorted(matches)
    return results


if __name__ == "__main__":
    print(json.dumps(find(Path(sys.argv[1])), indent=2))
