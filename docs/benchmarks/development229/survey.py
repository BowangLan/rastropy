"""Compare resolution of names found in public modules without calling user code."""

import importlib
import inspect
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def lookup(root, parts):
    current = importlib.import_module(root)
    path = [root]
    for name in parts:
        path.append(name)
        try:
            current = getattr(current, name)
        except AttributeError:
            current = importlib.import_module(".".join(path))
    return current


def identify(item):
    parts = item["target"].split(".")[1:]
    try:
        a = lookup("astropy", parts)
    except (AttributeError, ImportError, pytest.skip.Exception) as e:
        return "absent from reference", str(e)
    try:
        b = lookup("rastropy", parts)
    except (AttributeError, ImportError, pytest.skip.Exception) as e:
        return "unresolved", str(e)
    if not callable(a) or not callable(b):
        return "uncallable", None
    if a is b or (
        inspect.ismethod(a)
        and inspect.ismethod(b)
        and a.__self__ is b.__self__
        and a.__func__ is b.__func__
    ):
        return "shared", None
    return "distinct", None


if __name__ == "__main__":
    rows = json.loads((HERE / "raw/calls.json").read_bytes())["ranking"]
    data = {r["target"]: identify(r) for r in rows}
    Path(sys.argv[1]).write_text(json.dumps(data, indent=2) + "\n")
