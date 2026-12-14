"""Extend the unchanged frozen Snapshot with selected LightCurve observations.

All live aliases/classes remain producer facts, not independent hardware proof.
"""

from ..timeseries_support.snapshot import Snapshot as BaseSnapshot
from ..timeseries_support.snapshot import name


class Snapshot(BaseSnapshot):
    def __init__(self, store, *, save=True):
        super().__init__(store, save=save)
        self.live_arrays = []

    def array(self, original, label):
        self.live_arrays.append((original, self.np.asarray(original)))
        return super().array(original, label)

    def lightcurve(self, value):
        result = self.table(value)
        result["required_columns"] = list(value._required_columns)
        result["time_format_classes"] = {
            key: name(value[key]._time)
            for key in value.colnames
            if isinstance(value[key], self.Time)
        }
        result["mission_accessors"] = {
            key: self.encode(getattr(value, key), "accessor." + key)
            for key in ("mission", "targetid", "label", "quality_bitmask", "quality_mask")
        }
        # All unlisted distinct pairs were observed nonidentical and disjoint.
        # Include same-object and shares-memory separately; no pointer is stored.
        result["array_alias_observations"] = {
            "all_distinct_pairs_checked": True,
            "nonfalse_pairs": [
                {
                    "left": i,
                    "right": j,
                    "same_object": left[0] is right[0],
                    "shares_memory": bool(self.np.shares_memory(left[1], right[1])),
                }
                for i, left in enumerate(self.live_arrays)
                for j, right in enumerate(self.live_arrays[:i])
                if left[0] is right[0] or self.np.shares_memory(left[1], right[1])
            ],
            "producer_only": True,
        }
        return result
