"""Exercise receipt verification as well as the catalog artifact writer."""

import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.table import MaskedColumn, Table

from benchmarks.parity_artifacts import save_gate_outputs
from benchmarks.run import _check_gate_artifacts


def saved_table(directory):
    column = MaskedColumn([1.0, np.nan, 3.0], mask=[False, True, False], unit="Jy")
    table = Table({"source": np.array([2**53 + 1, 2**53 + 2, 2**53 + 3]), "flux": column})
    identities = {k + "_sha256": k * 5 for k in ("source", "runtime", "inputs")}
    args = SimpleNamespace(seed=7, **{"expected_" + k: v for k, v in identities.items()})
    case = dict(case="epoch_catalog_masked", tier="smoke", elements=len(table), **identities)
    metadata = dict(
        **case, seed=args.seed, rtol=0, atol=0, warnings={"astropy": [], "rastropy": []}
    )
    primary = save_gate_outputs(
        directory / "primary", {"astropy": table, "rastropy": table.copy()}, metadata
    )
    result = dict(
        **case,
        parity=dict(rtol=0, atol=0, warnings=[]),
        parity_artifacts=dict(primary=primary, controls={}),
    )
    _check_gate_artifacts(result, directory, args)
    return result, args


@pytest.mark.parametrize(
    "change",
    [
        "mask",
        "mask_dtype",
        "mask_shape",
        "fill",
        "hidden",
        "class",
        "duplicate",
        "hard",
        "length",
        "data",
    ],
)
def test_catalog_receipt_requires_bound_storage_and_valid_column_descriptors(tmp_path, change):
    result, args = saved_table(tmp_path)
    path = tmp_path / "primary" / "manifest.json"
    manifest = json.loads(path.read_text())
    cols = manifest["outputs"]["rastropy"]["columns"]
    col = cols[1]
    if change == "mask":
        del col["mask"]
    elif change == "mask_dtype":
        col["mask"]["dtype"] = "|u1"
    elif change == "mask_shape":
        col["mask"]["shape"] = [1, 3]
    elif change == "fill":
        col["fill_value"]["shape"] = [1]
    elif change == "hidden":
        col["data"]["blob"] = "0" * 64
    elif change == "class":
        col["class"] = "foreign.MaskedColumn"
    elif change == "duplicate":
        col["name"] = cols[0]["name"]
    elif change == "hard":
        col["hardmask"] = 0
    elif change == "length":
        cols[0]["data"]["shape"] = [2]
    elif change == "data":
        del col["data"]
    # Refresh the outer hash, forcing the reader to inspect the malformed node.
    path.write_text(json.dumps(manifest))
    result["parity_artifacts"]["primary"]["manifest_sha256"] = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()
    with pytest.raises(ValueError):
        _check_gate_artifacts(result, tmp_path, args)


def test_changed_mask_blob_is_rejected_even_with_intact_manifest(tmp_path):
    result, args = saved_table(tmp_path)
    path = tmp_path / "primary" / "manifest.json"
    manifest = json.loads(path.read_text())
    mask = manifest["outputs"]["astropy"]["columns"][1]["mask"]
    blob = path.parent / manifest["blobs"][mask["blob"]]["path"]
    raw = bytearray(blob.read_bytes())
    raw[-1] ^= 1
    blob.write_bytes(raw)
    with pytest.raises(ValueError, match="blob changed"):
        _check_gate_artifacts(result, tmp_path, args)
