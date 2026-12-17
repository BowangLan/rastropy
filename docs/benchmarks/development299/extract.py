"""Read only previously identified Unit calls in checksum-pinned source releases."""

import ast
import hashlib
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SURVEY = HERE.parent / "development229"


def extract(folder):
    inventory = json.loads((SURVEY / "raw/calls.json").read_bytes())
    row = next(r for r in inventory["ranking"] if r["target"] == "astropy.units.Unit")
    sources = json.loads((SURVEY / "releases.json").read_bytes())
    literals = []
    for project in row["projects"]:
        refs = [r for r in row["references"] if r["project"] == project]
        release = sources[project]
        path = folder / release["filename"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != release["sha256"]:
            raise ValueError(path)
        with tarfile.open(path) as tar:
            entries = {m.name.split("/", 1)[-1]: m for m in tar if m.isfile()}
            for name in sorted({r["file"] for r in refs}):
                data = tar.extractfile(entries[name]).read()
                if hashlib.sha256(data).hexdigest() != inventory["files"][project][name]:
                    raise ValueError(name)
                tree = ast.parse(data)
                for ref in refs:
                    if ref["file"] != name:
                        continue
                    target = next(
                        n
                        for n in ast.walk(tree)
                        if isinstance(n, ast.Call)
                        and n.lineno == ref["line"]
                        and n.col_offset == ref["column"]
                    )
                    if len(target.args) != 1 or target.keywords:
                        continue
                    value = target.args[0]
                    if isinstance(value, ast.Constant) and type(value.value) is str:
                        literals.append([project, name, ref["line"], value.value])
    return literals


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), indent=2))
