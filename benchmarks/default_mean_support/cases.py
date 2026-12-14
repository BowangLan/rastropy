"""Twelve fixed generated component inputs; no module-level science imports."""

GROUP_ROWS, BLOCK_ROWS = 100, 131072
VERSIONS = {"astropy": "7.2.4", "numpy": "2.5.5", "pyerfa": "2.0.1.5", "scipy": "1.18.1"}
KIND = "generated_default_nanmean_reduceat_component_NOT_whole_workflow"
POLICY = {
    "rounds": 12,
    "warmups_per_role": 1,
    "preflight_calls": 3,
    "resamples": 2000,
    "seed": 20261209,
    "max_RSS_bytes": 384 * 2**20,
    "reserve_bytes": 512 * 2**20,
    "timeout_seconds": 1200,
    "new_call_deadline_seconds": 1100,
    "artifact_limit_bytes": 512 * 2**20,
    "blob_limit_bytes": 480 * 2**20,
    "threads": 1,
    "automatic_retry": False,
}
# A declared balanced subset, not the complete factorial of these factors.
VARIANTS = {
    "f64_native_clean": ("=f8", False, False),
    "f64_bigendian_nan": (">f8", False, True),
    "f32_native_masked": ("=f4", True, True),
    "f32_bigendian_masked": (">f4", True, True),
}
CASES = {
    f"{tier}_{variant}": {
        "kind": KIND,
        "rows": n,
        "groups": n // GROUP_ROWS,
        "dtype": dtype,
        "masked": masked,
        "missing": missing,
        "group_rows": GROUP_ROWS,
        "block_rows": BLOCK_ROWS,
        "finite_pattern": "(row%2047)/1024 - 0.75; row%53==0 sets negative zero",
        "nan_pattern": "row%97==0 positive payload; group%223==0 negative payload"
        if missing
        else None,
        "mask_pattern": "row%113==0 or group%211==0" if masked else None,
        "generated_not_observed": True,
    }
    for tier, n in (("medium100k", 100000), ("large1m", 1000000), ("super10m", 10000000))
    for variant, (dtype, masked, missing) in VARIANTS.items()
}


def reach(value, spec):
    """Require one actual native default preparation, not an installed fallback."""
    assert value["mean_requested"] is True
    assert value["installed"] is value["restored"] is True
    assert value["active"] is False and value["issues"] == []
    assert value["full_state_equivalence_proven"] is False
    assert value["reduction_scope_installed_by_this_owner"] is True
    expected = {
        "default_mean_attempts": 1,
        "default_mean_accepted": 1,
        "default_mean_rows": spec["rows"],
        "default_mean_groups": spec["groups"],
    }
    assert value["reduction_counts_delta"] == expected
    reduction = value["reduction"]
    assert (
        reduction["route"] == "fresh_owner"
        and reduction["configuration_unchanged_on_reuse"] is True
    )
    before, after = reduction["before"], reduction["after"]
    assert before["default_mean_enabled"] is after["default_mean_enabled"] is True
    assert after["installed"] is after["restored"] is True
    assert after["active"] is False and after["issues"] == []
    delta = reduction["default_mean_counts_delta"]
    assert {k: delta.get(k, 0) for k in ("native_attempts", "accepted", "rows", "groups")} == {
        "native_attempts": 1,
        "accepted": 1,
        "rows": spec["rows"],
        "groups": spec["groups"],
    }
    for k in set(before["default_mean_counts"]) | set(after["default_mean_counts"]) | set(delta):
        assert delta.get(k, 0) == after["default_mean_counts"].get(k, 0) - before[
            "default_mean_counts"
        ].get(k, 0)
    assert not any(before["default_mean_counts"].values())
    assert not value["records"]  # This component executes no aggregate gap workpoint.
    assert value["index_counts_delta"].get("accepted", 0) == 0
    return {
        "reduction_counts_delta": expected,
        "default_mean_counts_delta": delta,
        "scope_configuration": {"default_mean_enabled": after["default_mean_enabled"]},
    }


class Fixture:
    def __init__(self, case):
        import numpy as np
        from astropy.utils.masked import Masked, get_data_and_mask

        self.np, self.unwrap = np, get_data_and_mask
        self.case, self.spec = case, CASES[case]
        spec = self.spec
        n = spec["rows"]
        dtype = np.dtype(spec["dtype"])
        data = np.empty(n, dtype=dtype)
        mask = np.empty(n, dtype=bool) if spec["masked"] else None
        native = np.dtype("f4" if dtype.itemsize == 4 else "f8")
        word = np.dtype("u4" if dtype.itemsize == 4 else "u8")
        positive = 0x7FC00123 if dtype.itemsize == 4 else 0x7FF8000000000123
        negative = 0xFFC00456 if dtype.itemsize == 4 else 0xFFF8000000000456
        sign = 0x80000000 if dtype.itemsize == 4 else 0x8000000000000000
        for begin in range(0, n, BLOCK_ROWS):
            end = min(n, begin + BLOCK_ROWS)
            index = np.arange(begin, end, dtype=np.int64)
            block = ((index % 2047).astype(np.float64) / 1024.0 - 0.75).astype(native)
            words = block.view(word)
            words[index % 53 == 0] = sign
            if spec["missing"]:
                words[index % 97 == 0] = positive
                words[(index // GROUP_ROWS) % 223 == 0] = negative
            data[begin:end] = block
            if mask is not None:
                mask[begin:end] = (index % 113 == 0) | ((index // GROUP_ROWS) % 211 == 0)
        self.values = data if mask is None else Masked(data, mask=mask, copy=False)
        self.starts = np.arange(0, n, GROUP_ROWS, dtype=np.intp)
        assert len(self.starts) == spec["groups"] and data.flags.c_contiguous
        raw, actual_mask = self.unwrap(self.values)
        assert raw.dtype == dtype and raw.shape == (n,)
        assert (actual_mask is not None) == spec["masked"]
        assert np.shares_memory(raw, data)

    @staticmethod
    def planning_bytes(spec):
        """Explicit planning estimate, never an asserted runtime upper bound."""
        n, b = spec["rows"], spec["groups"]
        width = 4 if spec["dtype"].endswith("4") else 8
        inputs = n * width + (n if spec["masked"] else 0) + 8 * b
        ref = n + 64 * b if not spec["missing"] else n * width + 10 * n + 64 * b
        native = n * width + (n if spec["masked"] else 0) + 24 * b
        return {
            "input_payload_bytes": inputs,
            "additional_estimate_bytes": max(ref, native) + 16 * 2**20,
            "generation_block_rows": BLOCK_ROWS,
            "estimate_is_not_upper_bound": True,
        }

    def capture(self, value, observer, *, inputs=False):
        raw, mask = self.unwrap(value)
        arrays = [raw] + ([] if mask is None else [mask]) + ([self.starts] if inputs else [])
        result = {
            "type": type(value).__module__ + "." + type(value).__qualname__,
            "kind": "input" if inputs else "output",
            "case": self.case,
            "public_shape": list(value.shape),
            "public_strides": list(value.strides),
            "public_flags": {
                k: bool(value.flags[k])
                for k in (
                    "C_CONTIGUOUS",
                    "F_CONTIGUOUS",
                    "OWNDATA",
                    "WRITEABLE",
                    "ALIGNED",
                    "WRITEBACKIFCOPY",
                )
            },
            "dtype_metadata": None
            if raw.dtype.metadata is None
            else observer.encode(dict(raw.dtype.metadata), "dtype_metadata"),
            "data": observer.array(raw, "data"),
            "mask": None if mask is None else observer.array(mask, "mask"),
            "starts": observer.array(self.starts, "starts") if inputs else None,
        }
        result["arrays"] = observer.rows
        result["alias_observations"] = [
            {
                "left": i,
                "right": j,
                "same_object": arrays[i] is arrays[j],
                "shares_memory": bool(self.np.shares_memory(arrays[i], arrays[j])),
            }
            for i in range(len(arrays))
            for j in range(i)
        ]
        if not inputs:
            original, original_mask = self.unwrap(self.values)
            result["shares_input_data"] = bool(self.np.shares_memory(raw, original))
            result["shares_input_mask"] = (
                False
                if mask is None or original_mask is None
                else bool(self.np.shares_memory(mask, original_mask))
            )
        return result


SUPPORT_SHA = {
    "statistics": "cb33e76a27def120120d3f5deb564d6da8dff452ce2f0cec52b2654f796601ac",
    "snapshot": "76faba97fcb8e020aa1e3e8ab682983572fd06a1e45f08d05662747a75734582",
    "runtime_observation": "b663a5b95900a6304545a092cc2580642410807c4aedceaf92dacd38c6fcdb5e",
}
